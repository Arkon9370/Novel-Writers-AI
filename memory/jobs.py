"""Durable job queue backed by the application's relational database."""
import os
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from memory.sql_models import GenerationJob, Novel, Project, User
from memory.sql_store import session_scope


def create_generation(project_id: str, thread_id: str, payload: dict) -> GenerationJob:
    with session_scope() as session:
        project = session.get(Project, project_id)
        if project is None:
            raise LookupError("Project not found")
        session.get(User, project.user_id, with_for_update=True)
        active = session.scalar(select(func.count()).select_from(GenerationJob).join(Novel).join(Project).where(
            Project.user_id == project.user_id, GenerationJob.active_novel_id.is_not(None),
        ))
        if active >= int(os.environ.get("NOVEL_MAX_ACTIVE_JOBS", "8")):
            raise RuntimeError("Complete or cancel a pending job before starting another generation.")
        novel = Novel(project_id=project_id, thread_id=thread_id, status="queued")
        session.add(novel)
        session.flush()
        job = GenerationJob(novel_id=novel.id, active_novel_id=novel.id, kind="generation", payload=payload)
        session.add(job)
        session.flush()
        return job


def enqueue(novel_id: str, kind: str, payload: dict) -> GenerationJob:
    try:
        with session_scope() as session:
            novel = session.get(Novel, novel_id)
            if novel is None:
                raise LookupError("Novel not found")
            if novel.status != "done":
                raise RuntimeError("Complete generation before requesting a revision.")
            job = GenerationJob(novel_id=novel_id, active_novel_id=novel_id, kind=kind, payload=payload)
            session.add(job)
            session.flush()
            return job
    except IntegrityError as exc:
        raise RuntimeError("A job is already active for this novel.") from exc


def get_job(job_id: str) -> GenerationJob | None:
    with session_scope() as session:
        return session.get(GenerationJob, job_id)


def active_job(novel_id: str) -> GenerationJob | None:
    with session_scope() as session:
        return session.scalar(select(GenerationJob).filter_by(active_novel_id=novel_id))


def latest_job(novel_id: str) -> GenerationJob | None:
    with session_scope() as session:
        return session.scalar(select(GenerationJob).filter_by(novel_id=novel_id)
                              .order_by(GenerationJob.created_at.desc()).limit(1))


def retry(job_id: str, preferences: dict | None = None) -> None:
    """Requeue a failed generation. The worker continues from its last saved checkpoint."""
    try:
        with session_scope() as session:
            job = session.get(GenerationJob, job_id)
            if job is None:
                raise LookupError("Job not found")
            values = {"status": "queued", "control": None, "detail": {}, "active_novel_id": job.novel_id,
                      "payload": {**job.payload, "preferences": preferences or job.payload.get("preferences")}}
            if job.kind != "generation" or session.execute(update(GenerationJob).where(
                GenerationJob.id == job_id, GenerationJob.status == "failed",
            ).values(**values)).rowcount != 1:
                raise RuntimeError("Only a failed generation can be retried.")
            session.get(Novel, job.novel_id).status = "queued"
    except IntegrityError as exc:
        raise RuntimeError("A job is already active for this novel.") from exc


def next_job() -> GenerationJob | None:
    with session_scope() as session:
        job = session.scalar(select(GenerationJob).where(GenerationJob.status.in_(("queued", "running")))
                             .order_by(GenerationJob.created_at).limit(1))
        if job and job.status == "queued":
            claimed = session.execute(update(GenerationJob).where(
                GenerationJob.id == job.id, GenerationJob.status == "queued",
            ).values(status="running"))
            if claimed.rowcount != 1:
                return None
        return job


def progress(job_id: str, detail: dict) -> str | None:
    with session_scope() as session:
        job = session.get(GenerationJob, job_id)
        job.detail = detail
        return job.control


def finish(job_id: str, status: str, novel_status: str, detail: dict) -> None:
    with session_scope() as session:
        job = session.get(GenerationJob, job_id)
        job.status = status
        job.detail = detail
        job.control = None
        if status in {"completed", "cancelled", "failed"}:
            job.active_novel_id = None
        session.get(Novel, job.novel_id).status = novel_status


def control(job_id: str, action: str, approval_id: str | None = None, note: str = "") -> None:
    with session_scope() as session:
        job = session.get(GenerationJob, job_id)
        if job is None:
            raise LookupError("Job not found")
        current = job.status
        updates = {}
        if action in {"approve", "reject", "revise"} and current == "waiting_for_approval":
            if approval_id != job.detail.get("approval_id"):
                raise RuntimeError("This approval is stale. Reload the current checkpoint.")
            payload = {**job.payload, "approval": action, "approval_id": approval_id}
            if action == "revise":
                if job.detail.get("stage") != "quality":
                    raise RuntimeError("Another revision is available only at a quality review.")
                payload.update(review_changes={"note": note}, review_changes_id=approval_id)
            updates = {"status": "queued", "control": None, "payload": payload}
        elif action == "resume" and current == "paused":
            updates = {"status": "queued", "control": None}
        elif action == "cancel" and current == "queued":
            updates = {"status": "cancelled", "control": None, "active_novel_id": None}
        elif action in {"pause", "cancel"} and current in {"running", "queued"} and job.kind == "generation":
            updates = {"control": action}
        elif action == "cancel" and current in {"paused", "waiting_for_approval"}:
            updates = {"status": "cancelled", "control": None, "active_novel_id": None}
        if not updates or session.execute(update(GenerationJob).where(
            GenerationJob.id == job_id, GenerationJob.status == current, GenerationJob.updated_at == job.updated_at,
        ).values(**updates)).rowcount != 1:
            raise RuntimeError("This action is unavailable for the current job state.")
        if updates.get("status") == "cancelled":
            session.get(Novel, job.novel_id).status = "cancelled"


def save_review_changes(job_id: str, approval_id: str, stage: str, changes: dict) -> None:
    with session_scope() as session:
        job = session.get(GenerationJob, job_id)
        if (job is None or job.status != "waiting_for_approval" or job.detail.get("stage") != stage
                or job.detail.get("approval_id") != approval_id):
            raise RuntimeError("This review is stale. Reload the current checkpoint.")
        payload = {**job.payload, "review_changes": changes, "review_changes_id": approval_id}
        updated = session.execute(update(GenerationJob).where(
            GenerationJob.id == job_id, GenerationJob.status == "waiting_for_approval",
            GenerationJob.updated_at == job.updated_at,
        ).values(payload=payload))
        if updated.rowcount != 1:
            raise RuntimeError("This review changed. Reload the current checkpoint.")
