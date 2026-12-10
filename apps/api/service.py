"""Application entry points for durable generation and revision jobs."""
from concurrent.futures import ThreadPoolExecutor
import os
import uuid

from config.preferences import Preferences
from memory import jobs, sql_store as db
from memory.project_locks import mutation_lock

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="novel-worker")


def schedule_worker() -> None:
    if os.environ.get("NOVEL_WORKER_MODE", "embedded") == "embedded":
        from apps.worker import drain_queue
        _executor.submit(drain_queue)


def start_generation(project_id: str, prompt: str, chapter_count: int | None = None, *,
                     overrides: dict | None = None, approvals: list[str] | None = None,
                     demo_revision: bool = False, schedule: bool = True,
                     preferences: Preferences | None = None) -> dict:
    thread_id = f"novel-{uuid.uuid4().hex}"
    parameters = dict(overrides or {})
    if chapter_count is not None:
        parameters["chapter_count"] = chapter_count
    with mutation_lock(project_id):
        job = jobs.create_generation(project_id, thread_id, {
            "prompt": prompt, "overrides": parameters, "approvals": approvals or [], "demo_revision": demo_revision,
            "preferences": preferences.model_dump(mode="json") if preferences else None,
        })
    if schedule:
        schedule_worker()
    return {"novel_id": job.novel_id, "thread_id": thread_id, "job_id": job.id}


def submit_feedback(novel_id: str, feedback_text: str, scene_id: str | None = None, *,
                    preferences: Preferences | None = None) -> dict:
    payload = {"text": feedback_text, "preferences": preferences.model_dump(mode="json") if preferences else None}
    with mutation_lock(novel_id):
        if scene_id is not None:
            with db.session_scope() as session:
                scene = db.scene_for_novel(session, novel_id, scene_id)
                payload["target"] = [scene.chapter.number, scene.number]
        job = jobs.enqueue(novel_id, "feedback", payload)
    schedule_worker()
    return {"job_id": job.id, "novel_id": novel_id}
