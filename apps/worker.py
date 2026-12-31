"""Single-host worker. The checkpoint volume is shared with the API."""
from __future__ import annotations

import logging
import signal
from threading import Event, Thread
from time import monotonic

from langgraph.types import Command
from agents.continuity_review import review_scene
from models.novel import SceneOutput

from config.preferences import Preferences, current_preferences
from graph.checkpoints import checkpoint_path, get_checkpointer
from graph.regeneration import apply_feedback
from graph.workflow import build_compiled_graph
from llm.provider import LLMError
from llm.usage import BudgetExceeded, job_context
from memory import jobs, sql_store as db
from memory.factory import get_story_bible
from models.state import new_state
from utils.file_locks import exclusive_file_lock

logger = logging.getLogger(__name__)
_stop = Event()


def _persist_scene(novel, state, draft):
    chapter = state["story_outline"].chapters[draft.chapter - 1]
    return db.upsert_chapter_scene(novel.id, chapter.number, chapter.title, chapter.objective,
                            draft.scene, draft.prose, draft.word_count, draft.quality_overall, draft.quality_status)


def _sync_generation(novel, state) -> None:
    spec = state.get("novel_specification")
    outline = state.get("story_outline")
    if spec:
        db.update_novel_status(novel.id, "running", spec.title, spec.model_dump(mode="json"),
                               outline.model_dump(mode="json") if outline else None)
    for draft in state.get("completed_scenes", {}).values():
        _persist_scene(novel, state, draft)
    for profile in state.get("characters", {}).values():
        db.upsert_character(novel.id, profile.name, profile.model_dump(mode="json"))


def _review(snapshot):
    return next((item for task in snapshot.tasks for item in task.interrupts), None)


def _generate(job, novel, graph, config) -> None:
    snapshot = graph.get_state(config)
    _sync_generation(novel, snapshot.values)
    review = _review(snapshot)
    payload = job.payload
    if review and payload.get("approval_id") == review.id:
        changes = payload.get("review_changes", {}) if payload.get("review_changes_id") == review.id else {}
        graph_input = Command(resume={review.id: {"action": payload["approval"], "changes": changes}})
    elif review:
        _wait_for_approval(job, review)
        return
    elif snapshot.values:
        graph_input = None
    else:
        state = new_state({"novel_id": novel.thread_id, "project_id": novel.project_id})
        state.update(raw_prompt=payload["prompt"], overrides=payload["overrides"],
                     approvals=payload["approvals"], demo_revision=payload["demo_revision"])
        state["overrides"] = {**state["overrides"], "reference_document_ids": _document_ids(novel.id)}
        graph_input = state

    detail = {"novel_id": novel.id, "thread_id": novel.thread_id}
    if _should_stop(job, detail):
        return
    if payload.get("approval_id") and review and review.value.get("stage") == "chapter":
        # Make the approved scene state durable before advancing to the next chapter.
        if payload.get("approval_id") == review.id and payload.get("approval") == "approve":
            get_story_bible(novel.thread_id).approve_chapter(review.value["chapter"])
    start = monotonic()
    with_graph = graph.stream(graph_input, config=config, durability="sync")
    try:
        for event in with_graph:
            for node, state in event.items():
                if node.startswith("__"):
                    continue
                if not state:
                    continue
                now = monotonic()
                db.record_agent_run(novel.id, node, "done", (now - start) * 1000)
                start = now
                detail = {**detail, "agent": node,
                          "chapter": state.get("current_chapter"),
                          "scene": state.get("current_scene")}
                if node in {"requirement_analyzer", "story_architect", "requirements_review", "planning_review"}:
                    spec = state.get("novel_specification")
                    outline = state.get("story_outline")
                    db.update_novel_status(novel.id, state.get("workflow_status", "running"),
                                           spec.title if spec else None, spec.model_dump(mode="json") if spec else None,
                                           outline.model_dump(mode="json") if outline else None)
                if node == "save_scene":
                    _persist_scene(novel, state, state["draft"])
                if _should_stop(job, detail):
                    return
    finally:
        with_graph.close()

    snapshot = graph.get_state(config)
    _sync_generation(novel, snapshot.values)
    review = _review(snapshot)
    if review:
        if review.value.get("stage") == "quality":
            # The author needs to read the draft before deciding, so save it with its flag.
            best = snapshot.values["best_draft"]
            _persist_scene(novel, snapshot.values, best.model_copy(update={
                "quality_overall": snapshot.values["best_score"].overall, "quality_status": "needs_attention"}))
        _wait_for_approval(job, review)
    elif snapshot.values.get("approval_rejected"):
        jobs.finish(job.id, "cancelled", "cancelled", detail)
    else:
        jobs.finish(job.id, "completed", "done", detail)


def _document_ids(novel_id):
    from memory.documents import list_documents
    return [document["id"] for document in list_documents(novel_id)]


def _wait_for_approval(job, review):
    jobs.finish(job.id, "waiting_for_approval", "waiting_for_approval",
                {"novel_id": job.novel_id, "approval_id": review.id, **review.value})


def _should_stop(job, detail) -> bool:
    action = jobs.progress(job.id, detail)
    if action == "pause":
        jobs.finish(job.id, "paused", "paused", detail)
    elif action == "cancel":
        jobs.finish(job.id, "cancelled", "cancelled", detail)
    elif not _stop.is_set():
        return False
    return True


def _revise(job, novel, graph, config) -> None:
    state = graph.get_state(config).values
    if not state or not state.get("story_outline"):
        raise RuntimeError("Generation checkpoint is unavailable.")
    if state.get("feedback_job_id") != job.id:
        # Prefer user-edited SQL prose as the source for subsequent feedback.
        scenes = dict(state.get("completed_scenes", {}))
        for chapter in db.list_chapters_with_scenes(novel.id):
            for scene in chapter["scenes"]:
                key = f"{chapter['number']}.{scene['number']}"
                if key in scenes and scenes[key].prose != scene["prose"]:
                    scenes[key] = scenes[key].model_copy(update={
                        "prose": scene["prose"], "word_count": scene["word_count"],
                        "new_events": [], "character_updates": {}, "unresolved_threads": [],
                    })
        target = job.payload.get("target")
        bible_status = get_story_bible(novel.thread_id).snapshot()["continuity"]
        state = apply_feedback({**state, "completed_scenes": scenes, "defer_bible": True}, job.payload["text"],
                               target=tuple(target) if target else None)
        state["_feedback_targets"] = [
            key for key in state["_feedback_targets"]
            if key not in scenes or scenes[key].prose != state["completed_scenes"][key].prose
            or bible_status.get(key, {}).get("status") != "current"
        ]
        graph.update_state(config, {
            "completed_scenes": state["completed_scenes"], "characters": state["characters"],
            "feedback_job_id": job.id, "_last_feedback_analysis": state["_last_feedback_analysis"],
            "_feedback_targets": state["_feedback_targets"],
        }, as_node="exporter")
    bible = get_story_bible(novel.thread_id)
    for key in state.get("_feedback_targets", []):
        draft = state["completed_scenes"][key]
        scene = _persist_scene(novel, state, draft)
        current = bible.snapshot()["continuity"].get(key, {})
        if current.get("version") != scene.version or current.get("status") != "current":
            earlier = bible.snapshot(before=(draft.chapter, draft.scene))["continuity"]
            blocked = any(entry["status"] != "current" for entry in earlier.values())
            bible.record_scene(draft, version=scene.version, invalidate_later=True, needs_review=blocked)
    jobs.finish(job.id, "completed", "done", {
        "novel_id": novel.id, "feedback_analysis": state["_last_feedback_analysis"],
    })


def _check_continuity(job, novel) -> None:
    bible = get_story_bible(novel.thread_id)
    pending = bible.snapshot()["continuity"]
    reviewed = 0
    conflict = False
    for chapter in db.list_chapters_with_scenes(novel.id):
        for scene in chapter["scenes"]:
            number = (chapter["number"], scene["number"])
            key = f"{number[0]}.{number[1]}"
            if pending.get(key, {}).get("status") not in {"needs_review", "conflict"}:
                continue
            jobs.progress(job.id, {"agent": "continuity_review", "chapter": number[0], "scene": number[1]})
            memory = bible.snapshot(before=number)
            facts = review_scene(scene["prose"], memory)
            draft = SceneOutput(chapter=number[0], scene=number[1], prose=scene["prose"],
                                new_events=facts.events, unresolved_threads=facts.threads,
                                character_updates={name: state for name, state in facts.character_states.items()
                                                   if name in memory["characters"]})
            bible.record_scene(draft, version=scene["version"], findings=facts.findings)
            reviewed += 1
            if facts.findings:
                conflict = True
                break
        if conflict:
            break
    jobs.finish(job.id, "completed", "done", {"novel_id": novel.id, "reviewed": reviewed, "conflict": conflict})


def drain_queue() -> None:
    path = checkpoint_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with exclusive_file_lock(path.with_suffix(".worker.lock"), blocking=False) as acquired:
        if not acquired:
            return
        while not _stop.is_set() and (job := jobs.next_job()):
            novel = db.get_novel(job.novel_id)
            token = job_context.set(job.id)
            preferences = current_preferences.set(None)
            try:
                if values := job.payload.get("preferences"):
                    current_preferences.set(Preferences.model_validate(values))
                if job.kind == "continuity":
                    _check_continuity(job, novel)
                    continue
                with get_checkpointer() as saver:
                    graph = build_compiled_graph(checkpointer=saver)
                    config = {"configurable": {"thread_id": novel.thread_id}, "recursion_limit": 20_000}
                    if job.kind == "generation":
                        _generate(job, novel, graph, config)
                    else:
                        _revise(job, novel, graph, config)
            except Exception as exc:
                logger.error("Job %s failed (%s)", job.id, type(exc).__name__)
                # These two carry messages written for the author. Others may quote private content.
                message = str(exc) if isinstance(exc, (BudgetExceeded, LLMError)) else f"Job failed ({type(exc).__name__})."
                jobs.finish(job.id, "failed", "failed" if job.kind == "generation" else "done",
                            {"novel_id": job.novel_id, "error": message})
            finally:
                current_preferences.reset(preferences)
                job_context.reset(token)


def _heartbeat() -> None:
    path = checkpoint_path().parent / "worker.heartbeat"
    path.parent.mkdir(parents=True, exist_ok=True)
    while not _stop.is_set():
        path.touch()
        _stop.wait(5)


def main() -> None:
    signal.signal(signal.SIGTERM, lambda *_: _stop.set())
    signal.signal(signal.SIGINT, lambda *_: _stop.set())
    db.init_db()
    Thread(target=_heartbeat, daemon=True).start()
    while not _stop.is_set():
        drain_queue()
        _stop.wait(0.5)


if __name__ == "__main__":
    main()
