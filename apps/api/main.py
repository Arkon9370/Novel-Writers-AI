"""
apps/api/main.py
-------------------
FastAPI backend (Section 31/56). Thin HTTP layer over apps/api/service.py
and memory/{sql_store,redis_store}.py -- no business logic here per
Rule 3 ("do not put business logic inside the frontend" implies the API
layer should be similarly thin and push logic into services/agents).

Run:
    uvicorn apps.api.main:app --reload --port 8000
"""
from __future__ import annotations
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from memory import sql_store as db
from memory import redis_store as rs
from apps.api import service


@asynccontextmanager
async def _lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="Multi-Agent Novel Writer API", version="0.5.0", lifespan=_lifespan)


# ------------------------------------------------------------- schemas

class CreateProjectRequest(BaseModel):
    email: str
    project_name: str


class StartNovelRequest(BaseModel):
    project_id: str
    prompt: str
    chapter_count: int | None = None


class FeedbackRequest(BaseModel):
    text: str


# ---------------------------------------------------------------- routes

@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/projects")
def create_project(req: CreateProjectRequest):
    user = db.get_or_create_user(req.email)
    project = db.create_project(user.id, req.project_name)
    return {"project_id": project.id, "user_id": user.id, "name": project.name}


@app.post("/novels")
def start_novel(req: StartNovelRequest):
    try:
        result = service.start_generation(req.project_id, req.prompt, req.chapter_count)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return result


@app.get("/novels/{novel_id}")
def get_novel(novel_id: str):
    novel = db.get_novel(novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="Novel not found")
    activity = rs.get_agent_activity(novel.thread_id)
    return {
        "id": novel.id, "title": novel.title, "status": novel.status,
        "thread_id": novel.thread_id, "specification": novel.specification_json,
        "agent_activity": activity,
    }


@app.get("/novels/{novel_id}/chapters")
def get_chapters(novel_id: str):
    novel = db.get_novel(novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="Novel not found")
    return {"chapters": db.list_chapters_with_scenes(novel_id)}


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    status = rs.get_job_status(job_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return status


@app.post("/novels/{novel_id}/feedback")
def submit_feedback(novel_id: str, req: FeedbackRequest):
    try:
        result = service.submit_feedback(novel_id, req.text)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return result


@app.get("/novels/{novel_id}/export/markdown")
def export_markdown_file(novel_id: str):
    novel = db.get_novel(novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="Novel not found")

    from graph.checkpoints import get_checkpointer
    from graph.workflow import build_compiled_graph, run_exporter
    with get_checkpointer() as checkpointer:
        pipeline = build_compiled_graph(checkpointer=checkpointer)
        snapshot = pipeline.get_state({"configurable": {"thread_id": novel.thread_id}})
        if not snapshot.values:
            raise HTTPException(status_code=404, detail="No generated content found for this novel")
        result = run_exporter(snapshot.values)

    path = result["export_paths"]["markdown"]
    return FileResponse(path, filename=path.split("/")[-1], media_type="text/markdown")
