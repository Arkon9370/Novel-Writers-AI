"""
apps/api/service.py
----------------------
Bridges the LangGraph pipeline to durable storage. Runs generation in a
background thread (LangGraph's `.invoke()` is synchronous/blocking), and
mirrors progress into Redis (fast polling) and Postgres/SQLite (durable
record) as it goes -- the checkpointer remains the source of truth for
resuming a specific run; SQL is the queryable, joinable, cross-novel view
(Section 22: "storage layer must be abstracted", each store used for
what it's good at).
"""
from __future__ import annotations
import threading
import time
import uuid

from models.state import new_state
from graph.workflow import build_compiled_graph
from graph.checkpoints import get_checkpointer
from graph.regeneration import apply_feedback
from memory import sql_store as db
from memory import redis_store as rs
from utils.logger import info, error as log_error


def start_generation(project_id: str, prompt: str, chapter_count: int | None = None) -> dict:
    thread_id = f"novel-{uuid.uuid4().hex[:10]}"
    novel = db.create_novel(project_id=project_id, thread_id=thread_id, title="")
    job_id = f"job-{uuid.uuid4().hex[:10]}"

    if not rs.acquire_generation_lock(thread_id):
        raise RuntimeError(f"Generation already in progress for thread {thread_id}")

    rs.set_job_status(job_id, "queued", {"novel_id": novel.id, "thread_id": thread_id})
    db.update_novel_status(novel.id, status="queued")

    def _run():
        rs.set_job_status(job_id, "running", {"novel_id": novel.id, "thread_id": thread_id})
        db.update_novel_status(novel.id, status="running")
        try:
            with get_checkpointer() as checkpointer:
                pipeline = build_compiled_graph(checkpointer=checkpointer)
                state = new_state({"project_id": project_id, "novel_id": thread_id})
                state["raw_prompt"] = prompt
                state["overrides"] = {"chapter_count": chapter_count} if chapter_count else {}
                config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 300}

                last_quality_score = None
                for event in pipeline.stream(state, config=config):
                    node = list(event.keys())[0]
                    rs.set_agent_activity(thread_id, node, "done")
                    node_state = event[node]
                    if node == "quality_judge" and node_state.get("quality_score"):
                        last_quality_score = node_state["quality_score"]
                    if node_state.get("novel_specification"):
                        db.update_novel_status(
                            novel.id, status=node_state.get("workflow_status", "running"),
                            title=node_state["novel_specification"].title,
                            specification_json=node_state["novel_specification"].model_dump(mode="json"),
                        )
                    if node_state.get("story_outline"):
                        db.update_novel_status(
                            novel.id, status=node_state.get("workflow_status", "running"),
                            outline_json=node_state["story_outline"].model_dump(mode="json"),
                        )
                    if node == "save_scene" and node_state.get("draft"):
                        draft = node_state["draft"]
                        outline = node_state.get("story_outline")
                        chapter_meta = next((c for c in outline.chapters if c.number == draft.chapter), None) if outline else None
                        db.upsert_chapter_scene(
                            novel.id, draft.chapter,
                            chapter_title=chapter_meta.title if chapter_meta else f"Chapter {draft.chapter}",
                            chapter_objective=chapter_meta.objective if chapter_meta else "",
                            scene_number=draft.scene, prose=draft.prose, word_count=draft.word_count,
                            quality_overall=(last_quality_score.overall if last_quality_score else 0.0),
                        )
                        for char in node_state.get("characters", {}).values():
                            db.upsert_character(novel.id, char.name, char.model_dump(mode="json"))

                final_state = pipeline.get_state(config).values
                db.update_novel_status(novel.id, status=final_state.get("workflow_status", "done"))
                rs.set_job_status(job_id, "completed", {
                    "novel_id": novel.id, "thread_id": thread_id,
                    "export_paths": final_state.get("export_paths", {}),
                })
                info(f"Generation job {job_id} completed for novel {novel.id}")
        except Exception as exc:
            log_error(f"Generation job {job_id} failed: {exc}")
            db.update_novel_status(novel.id, status="failed")
            rs.set_job_status(job_id, "failed", {"error": str(exc)})
        finally:
            rs.release_generation_lock(thread_id)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    return {"novel_id": novel.id, "thread_id": thread_id, "job_id": job_id}


def submit_feedback(novel_id: str, feedback_text: str) -> dict:
    novel = db.get_novel(novel_id)
    if novel is None:
        raise ValueError(f"Novel {novel_id} not found")

    job_id = f"job-{uuid.uuid4().hex[:10]}"
    if not rs.acquire_generation_lock(novel.thread_id):
        raise RuntimeError("A generation/revision is already in progress for this novel")

    rs.set_job_status(job_id, "queued", {"novel_id": novel_id, "kind": "feedback"})

    def _run():
        rs.set_job_status(job_id, "running", {"novel_id": novel_id, "kind": "feedback"})
        try:
            with get_checkpointer() as checkpointer:
                pipeline = build_compiled_graph(checkpointer=checkpointer)
                config = {"configurable": {"thread_id": novel.thread_id}}
                snapshot = pipeline.get_state(config)
                if not snapshot.values:
                    raise RuntimeError("No checkpointed state found for this novel")

                updated = apply_feedback(snapshot.values, feedback_text)

                db.record_feedback(novel_id, feedback_text, updated.get("_last_feedback_analysis", {}))
                for key, scene in updated.get("completed_scenes", {}).items():
                    chapter_num, scene_num = (int(x) for x in key.split("."))
                    outline = updated.get("story_outline")
                    chapter_meta = next((c for c in outline.chapters if c.number == chapter_num), None) if outline else None
                    db.upsert_chapter_scene(
                        novel_id, chapter_num,
                        chapter_title=chapter_meta.title if chapter_meta else f"Chapter {chapter_num}",
                        chapter_objective=chapter_meta.objective if chapter_meta else "",
                        scene_number=scene_num, prose=scene.prose, word_count=scene.word_count,
                    )
                db.update_novel_status(novel_id, status="done")
                rs.set_job_status(job_id, "completed", {
                    "novel_id": novel_id, "export_paths": updated.get("export_paths", {}),
                    "feedback_analysis": updated.get("_last_feedback_analysis", {}),
                })
        except Exception as exc:
            log_error(f"Feedback job {job_id} failed: {exc}")
            rs.set_job_status(job_id, "failed", {"error": str(exc)})
        finally:
            rs.release_generation_lock(novel.thread_id)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    return {"job_id": job_id, "novel_id": novel_id}
