"""FastAPI routes for projects, writing, review, reference material and exports."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import os
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, StringConstraints, ValidationError
from sqlalchemy import select, text
from starlette.concurrency import run_in_threadpool
from typing import Annotated

from apps.api import service
from apps.api.preferences import router as preferences_router
from config.preferences import current_preferences
from apps.api.projects import purge_project
from apps.api.auth import Principal, authorize_project
from exporters.manuscript import MIME_TYPES, language_code, render
from llm.router import execution_mode
from llm.usage import summarize
from memory import jobs, sql_store as db
from memory.documents import (
    MAX_UPLOAD_SIZE, delete_document, list_documents, reindex_document, search_documents, store_document,
)
from memory.factory import get_story_bible
from memory.project_locks import mutation_lock
from memory.preferences import get_preferences
from memory.sql_models import AgentRun, Novel, Project
from models.novel import Character, NovelSpecification, StoryOutline, WorldProfile

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]


@asynccontextmanager
async def _lifespan(_: FastAPI):
    db.init_db()
    service.schedule_worker()
    yield


app = FastAPI(title="Multi-Agent Novel Writer API", version="0.6.0", lifespan=_lifespan)
routes = APIRouter()
origins = [origin.strip() for origin in os.environ.get("NOVEL_CORS_ORIGINS", "").split(",") if origin.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins,
                       allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def identify_request(request: Request, call_next):
    request_id = uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


class CreateProjectRequest(BaseModel):
    email: ShortText = "local@example.invalid"
    project_name: ShortText


class RenameProjectRequest(BaseModel):
    name: ShortText


class StartNovelRequest(BaseModel):
    project_id: str
    prompt: Description
    title: ShortText | None = None
    genre: ShortText | None = None
    chapter_count: int | None = Field(default=None, ge=1, le=100)
    scenes_per_chapter: int | None = Field(default=None, ge=1, le=12)
    target_word_count: int | None = Field(default=None, ge=1, le=500_000)
    approvals: list[Literal["requirements", "planning", "chapter", "final"]] = Field(default_factory=list, max_length=4)
    demo_revision: bool = False


class FeedbackRequest(BaseModel):
    text: Description


class SceneEdit(BaseModel):
    prose: Annotated[str, StringConstraints(min_length=1, max_length=150_000)]
    version: int = Field(ge=1)


class RestoreRequest(BaseModel):
    version: int = Field(ge=1)
    restore_version: int = Field(ge=1)


class JobControl(BaseModel):
    action: Literal["pause", "resume", "cancel", "approve", "reject", "revise", "retry"]
    approval_id: str | None = None
    note: str = Field(default="", max_length=2000)


class ReviewChanges(BaseModel):
    approval_id: str
    values: dict


def _review_values(novel: Novel, stage: str, original: dict) -> dict:
    job = jobs.active_job(novel.id)
    if (job and job.status == "waiting_for_approval" and job.detail.get("stage") == stage
            and job.payload.get("review_changes_id") == job.detail.get("approval_id")):
        return job.payload["review_changes"]
    return original


def _novel(novel_id: str, principal: str | None) -> Novel:
    novel = db.get_novel(novel_id)
    if novel is None:
        raise HTTPException(404, "Novel not found")
    authorize_project(novel.project_id, principal)
    return novel


def _job(job_id: str, principal: str | None):
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    _novel(job.novel_id, principal)
    return job


def _job_data(job):
    return {"id": job.id, "kind": job.kind, "status": job.status,
            "detail": job.detail, "created_at": job.created_at, "updated_at": job.updated_at}


def _project_data(project: Project, novels: list[Novel]) -> dict:
    return {"project_id": project.id, "name": project.name, "user_id": project.user_id,
            "novels": [{"id": novel.id, "title": novel.title, "status": novel.status,
                        "updated_at": novel.updated_at} for novel in novels]}


@routes.get("/health")
def health():
    return {"status": "ok"}


@routes.get("/ready")
def readiness():
    try:
        with db.get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(503, "Database unavailable") from exc
    return {"status": "ready"}


@routes.get("/settings")
def settings():
    return {"mode": execution_mode(), "authenticated": bool(os.environ.get("NOVEL_AUTH_SECRET"))}


@routes.get("/projects")
def list_projects(principal: Principal, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    with db.session_scope() as session:
        query = select(Project).order_by(Project.created_at.desc()).offset(offset).limit(limit)
        if principal:
            query = query.where(Project.user_id == principal)
        projects = session.scalars(query).all()
        novels = session.scalars(select(Novel).where(Novel.project_id.in_([project.id for project in projects]))
                                 .order_by(Novel.updated_at.desc())).all()
    return {"projects": [_project_data(project, [novel for novel in novels if novel.project_id == project.id])
                         for project in projects]}


@routes.post("/projects")
def create_project(req: CreateProjectRequest, principal: Principal):
    user_id = principal or db.get_or_create_user(req.email).id
    return _project_data(db.create_project(user_id, req.project_name), [])


@routes.get("/projects/{project_id}")
def get_project(project_id: str, principal: Principal):
    project = authorize_project(project_id, principal)
    with db.session_scope() as session:
        novels = list(session.scalars(select(Novel).filter_by(project_id=project.id)))
    return _project_data(project, novels)


@routes.patch("/projects/{project_id}")
def rename_project(project_id: str, req: RenameProjectRequest, principal: Principal):
    authorize_project(project_id, principal)
    with db.session_scope() as session:
        session.get(Project, project_id).name = req.name
    return get_project(project_id, principal)


@routes.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: str, principal: Principal):
    authorize_project(project_id, principal)
    try:
        purge_project(project_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@routes.post("/novels")
def start_novel(req: StartNovelRequest, principal: Principal):
    authorize_project(req.project_id, principal)
    overrides = req.model_dump(include={"title", "genre", "scenes_per_chapter", "target_word_count"}, exclude_none=True)
    try:
        return service.start_generation(req.project_id, req.prompt, req.chapter_count, overrides=overrides,
                                        approvals=req.approvals, demo_revision=req.demo_revision,
                                        preferences=get_preferences(principal))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(429, str(exc)) from exc


@routes.get("/novels/{novel_id}")
def get_novel(novel_id: str, principal: Principal):
    novel = _novel(novel_id, principal)
    job = jobs.active_job(novel.id)
    latest = job or jobs.latest_job(novel.id)
    with db.session_scope() as session:
        runs = session.scalars(select(AgentRun).filter_by(novel_id=novel.id)
                               .order_by(AgentRun.created_at.desc()).limit(100)).all()
    activity = {}
    for run in runs:
        activity.setdefault(run.agent, {"status": run.status, "ts": run.created_at, "duration_ms": run.duration_ms})
    return {"id": novel.id, "title": novel.title, "status": novel.status,
            "thread_id": novel.thread_id, "specification": _review_values(novel, "requirements", novel.specification_json),
            "outline": _review_values(novel, "planning", novel.outline_json),
            "agent_activity": activity, "active_job": _job_data(job) if job else None,
            "failed_job": _job_data(latest) if latest and latest.status == "failed" else None}


@routes.get("/novels/{novel_id}/specification")
def get_specification(novel_id: str, principal: Principal):
    novel = _novel(novel_id, principal)
    return _review_values(novel, "requirements", novel.specification_json)


@routes.get("/novels/{novel_id}/outline")
def get_outline(novel_id: str, principal: Principal):
    novel = _novel(novel_id, principal)
    return _review_values(novel, "planning", novel.outline_json)


def _save_review(novel: Novel, stage: str, req: ReviewChanges, model, current: dict):
    job = jobs.active_job(novel.id)
    if job is None:
        raise HTTPException(409, "This novel is not waiting for review.")
    try:
        if req.values.keys() - model.model_fields.keys():
            raise ValueError("Unknown review field")
        values = model.model_validate({**current, **req.values})
        if stage == "planning" and [chapter.number for chapter in values.chapters] != [
            chapter["number"] for chapter in novel.outline_json.get("chapters", [])
        ]:
            raise ValueError("The edited outline must preserve its chapter numbering.")
        if stage == "requirements":
            values.reference_document_ids = current.get("reference_document_ids", [])
        payload = values.model_dump(mode="json")
        jobs.save_review_changes(job.id, req.approval_id, stage, payload)
        return payload
    except (ValidationError, ValueError) as exc:
        raise HTTPException(422, "Invalid review fields") from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@routes.patch("/novels/{novel_id}/specification")
def change_specification(novel_id: str, req: ReviewChanges, principal: Principal):
    novel = _novel(novel_id, principal)
    values = _review_values(novel, "requirements", novel.specification_json)
    return _save_review(novel, "requirements", req, NovelSpecification, values)


@routes.patch("/novels/{novel_id}/outline")
def change_outline(novel_id: str, req: ReviewChanges, principal: Principal):
    novel = _novel(novel_id, principal)
    values = _review_values(novel, "planning", novel.outline_json)
    return _save_review(novel, "planning", req, StoryOutline, values)


@routes.get("/novels/{novel_id}/chapters")
def get_chapters(novel_id: str, principal: Principal):
    _novel(novel_id, principal)
    return {"chapters": db.list_chapters_with_scenes(novel_id)}


def _edit(novel_id, scene_id, principal, prose, version, restore=None):
    with mutation_lock(novel_id):
        novel = _novel(novel_id, principal)
        if novel.status != "done" or jobs.active_job(novel_id):
            raise HTTPException(409, "Wait for generation and revision to finish before editing.")
        try:
            with db.session_scope() as session:
                scene = db.scene_for_novel(session, novel_id, scene_id)
                chapter_number, scene_number = scene.chapter.number, scene.number
            edited = db.edit_scene(novel_id, scene_id, prose, version, restore)
            if version != edited["version"]:
                from models.novel import SceneOutput
                get_story_bible(novel.thread_id).record_scene(
                    SceneOutput(chapter=chapter_number, scene=scene_number, prose=edited["prose"]),
                    version=edited["version"], invalidate_later=True, needs_review=True,
                )
            return edited
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc

@routes.patch("/novels/{novel_id}/scenes/{scene_id}")
def edit_scene(novel_id: str, scene_id: str, req: SceneEdit, principal: Principal):
    return _edit(novel_id, scene_id, principal, req.prose, req.version)


@routes.post("/novels/{novel_id}/scenes/{scene_id}/restore")
def restore_scene(novel_id: str, scene_id: str, req: RestoreRequest, principal: Principal):
    return _edit(novel_id, scene_id, principal, None, req.version, req.restore_version)


@routes.get("/novels/{novel_id}/scenes/{scene_id}/versions")
def list_versions(novel_id: str, scene_id: str, principal: Principal):
    _novel(novel_id, principal)
    try:
        return {"versions": db.list_scene_versions(novel_id, scene_id)}
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@routes.get("/novels/{novel_id}/story-bible")
def story_bible(novel_id: str, principal: Principal):
    novel = _novel(novel_id, principal)
    return get_story_bible(novel.thread_id).snapshot()


def _editable_bible(novel_id: str, principal: str | None):
    novel = _novel(novel_id, principal)
    job = jobs.active_job(novel_id)
    planning_review = job and job.status == "waiting_for_approval" and job.detail.get("stage") == "planning"
    if not planning_review and (job or novel.status != "done"):
        raise HTTPException(409, "Edit the Story Bible during planning review or after the current job finishes.")
    return get_story_bible(novel.thread_id)


@routes.put("/novels/{novel_id}/story-bible/world")
def edit_world(novel_id: str, world: WorldProfile, principal: Principal):
    with mutation_lock(novel_id):
        bible = _editable_bible(novel_id, principal)
        bible.edit_world(world)
        return bible.snapshot()


@routes.put("/novels/{novel_id}/story-bible/characters/{character_id}")
def edit_character(novel_id: str, character_id: str, character: Character, principal: Principal):
    if character.id != character_id or not character.name.strip() or len(character.name) > 200:
        raise HTTPException(422, "Use the current character ID and a nonempty name of at most 200 characters.")
    character.name = character.name.strip()
    with mutation_lock(novel_id):
        bible = _editable_bible(novel_id, principal)
        try:
            bible.edit_character(character_id, character)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return bible.snapshot()


@routes.post("/novels/{novel_id}/continuity/recheck")
def recheck_continuity(novel_id: str, principal: Principal):
    with mutation_lock(novel_id):
        novel = _novel(novel_id, principal)
        bible = get_story_bible(novel.thread_id)
        if not any(entry["status"] != "current" for entry in bible.snapshot()["continuity"].values()):
            raise HTTPException(409, "There are no continuity changes to review.")
        try:
            job = jobs.enqueue(novel.id, "continuity", {"preferences": get_preferences(principal).model_dump(mode="json")})
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc
    service.schedule_worker()
    return {"job_id": job.id, "novel_id": novel.id}


@routes.get("/novels/{novel_id}/documents")
def documents(novel_id: str, principal: Principal):
    _novel(novel_id, principal)
    return {"documents": list_documents(novel_id)}


def _store_for_novel(novel_id: str, principal: str | None, filename: str, data: bytes):
    with mutation_lock(novel_id):
        novel = _novel(novel_id, principal)
        token = current_preferences.set(get_preferences(principal))
        try:
            return store_document(novel.id, novel.thread_id, filename, data)
        finally:
            current_preferences.reset(token)


@routes.post("/novels/{novel_id}/documents")
async def upload(novel_id: str, file: UploadFile, principal: Principal):
    await run_in_threadpool(_novel, novel_id, principal)
    try:
        data = await file.read(MAX_UPLOAD_SIZE + 1)
        if len(data) > MAX_UPLOAD_SIZE:
            raise HTTPException(413, "The file exceeds 10 MiB.")
        return await run_in_threadpool(_store_for_novel, novel_id, principal, file.filename or "", data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        await file.close()


@routes.get("/novels/{novel_id}/documents/search")
def retrieve(novel_id: str, principal: Principal, q: str = Query(min_length=1, max_length=1000),
             limit: int = Query(5, ge=1, le=20)):
    novel = _novel(novel_id, principal)
    return {"results": search_documents(novel.thread_id, q, limit)}


@routes.delete("/novels/{novel_id}/documents/{document_id}", status_code=204)
def remove_document(novel_id: str, document_id: str, principal: Principal):
    with mutation_lock(novel_id):
        novel = _novel(novel_id, principal)
        try:
            delete_document(novel.id, novel.thread_id, document_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc

@routes.post("/novels/{novel_id}/documents/{document_id}/reindex")
def reindex(novel_id: str, document_id: str, principal: Principal):
    with mutation_lock(novel_id):
        novel = _novel(novel_id, principal)
        try:
            token = current_preferences.set(get_preferences(principal))
            try:
                return reindex_document(novel.id, novel.thread_id, document_id)
            finally:
                current_preferences.reset(token)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

@routes.get("/jobs/{job_id}")
def get_job(job_id: str, principal: Principal):
    return _job_data(_job(job_id, principal))


@routes.get("/jobs/{job_id}/usage")
def job_usage(job_id: str, principal: Principal):
    _job(job_id, principal)
    return {"agents": summarize(job_id)}


@routes.post("/jobs/{job_id}/control")
def control_job(job_id: str, req: JobControl, principal: Principal):
    job = _job(job_id, principal)
    try:
        with mutation_lock(job.novel_id):
            if req.action == "retry":
                # Use current settings, because a different model or timeout is often the fix.
                jobs.retry(job_id, get_preferences(principal).model_dump(mode="json"))
            else:
                jobs.control(job_id, req.action, req.approval_id, req.note)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    service.schedule_worker()
    return _job_data(jobs.get_job(job_id))


@routes.get("/jobs/{job_id}/events")
async def job_events(job_id: str, request: Request, principal: Principal):
    await run_in_threadpool(_job, job_id, principal)

    async def events():
        last = None
        while not await request.is_disconnected():
            job = await run_in_threadpool(jobs.get_job, job_id)
            payload = json.dumps(_job_data(job))
            if payload != last:
                yield f"data: {payload}\n\n"
                last = payload
            else:
                yield ": keepalive\n\n"
            if job.status in {"completed", "failed", "cancelled", "paused", "waiting_for_approval"}:
                return
            await asyncio.sleep(0.5)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@routes.post("/novels/{novel_id}/feedback")
@routes.post("/novels/{novel_id}/scenes/{scene_id}/regenerate")
def submit_feedback(novel_id: str, req: FeedbackRequest, principal: Principal, scene_id: str | None = None):
    _novel(novel_id, principal)
    try:
        return service.submit_feedback(novel_id, req.text, scene_id, preferences=get_preferences(principal))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@routes.get("/novels/{novel_id}/export/{format_name}")
def export_manuscript(novel_id: str, format_name: str, principal: Principal,
                      chapter: list[int] | None = Query(default=None)):
    novel = _novel(novel_id, principal)
    if format_name not in MIME_TYPES:
        raise HTTPException(404, "Unknown export format")
    chapters = db.list_chapters_with_scenes(novel_id)
    if chapter:
        chapters = [item for item in chapters if item["number"] in chapter]
    if not chapters:
        raise HTTPException(404, "No manuscript content found")
    suffix, media = MIME_TYPES[format_name]
    title = novel.title or "Manuscript"
    try:
        payload = render(format_name, title, chapters, novel.id,
                         language_code((novel.specification_json or {}).get("writing_language")))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return Response(payload, media_type=media, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(title, safe='')}.{suffix}",
        "Cache-Control": "private, no-store",
    })


routes.include_router(preferences_router)
app.include_router(routes, prefix="/api/v1")
app.include_router(routes, include_in_schema=False)
