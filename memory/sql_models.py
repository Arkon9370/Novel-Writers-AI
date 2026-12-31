"""
memory/sql_models.py
-----------------------
SQLAlchemy ORM models for the durable relational store (Section 22).
Runs against PostgreSQL in production; the engine/session factory in
memory/sql_store.py accepts any SQLAlchemy-compatible URL, including
SQLite, so tests don't require a live Postgres instance -- though the
integration test in tests/test_sql_store.py does exercise a real
Postgres connection when one is reachable (see that file's fixture).
"""
from __future__ import annotations
import time
import uuid
from sqlalchemy import String, Integer, Float, Text, ForeignKey, JSON, DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String, unique=True)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

    projects: Mapped[list["Project"]] = relationship(back_populates="user")


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

    user: Mapped["User"] = relationship(back_populates="projects")
    novels: Mapped[list["Novel"]] = relationship(back_populates="project")


class Novel(Base):
    __tablename__ = "novels"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String, ForeignKey("projects.id"))
    title: Mapped[str] = mapped_column(String, default="")
    specification_json: Mapped[dict] = mapped_column(JSON, default=dict)
    outline_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String, default="idle")
    thread_id: Mapped[str] = mapped_column(String, default="")  # LangGraph checkpoint thread id
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    updated_at: Mapped[float] = mapped_column(Float, default=time.time, onupdate=time.time)

    project: Mapped["Project"] = relationship(back_populates="novels")
    chapters: Mapped[list["Chapter"]] = relationship(back_populates="novel", cascade="all, delete-orphan")
    characters: Mapped[list["CharacterRow"]] = relationship(back_populates="novel", cascade="all, delete-orphan")
    revisions: Mapped[list["Revision"]] = relationship(back_populates="novel", cascade="all, delete-orphan")
    feedback: Mapped[list["Feedback"]] = relationship(back_populates="novel", cascade="all, delete-orphan")
    agent_runs: Mapped[list["AgentRun"]] = relationship(back_populates="novel", cascade="all, delete-orphan")


class Chapter(Base):
    __tablename__ = "chapters"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    novel_id: Mapped[str] = mapped_column(String, ForeignKey("novels.id"))
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String, default="")
    objective: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

    novel: Mapped["Novel"] = relationship(back_populates="chapters")
    scenes: Mapped[list["Scene"]] = relationship(back_populates="chapter", cascade="all, delete-orphan")


class Scene(Base):
    __tablename__ = "scenes"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    chapter_id: Mapped[str] = mapped_column(String, ForeignKey("chapters.id"))
    number: Mapped[int] = mapped_column(Integer)
    prose: Mapped[str] = mapped_column(Text, default="")
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    quality_overall: Mapped[float] = mapped_column(Float, default=0.0)
    quality_status: Mapped[str] = mapped_column(String, default="", server_default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

    chapter: Mapped["Chapter"] = relationship(back_populates="scenes")


class CharacterRow(Base):
    __tablename__ = "characters"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    novel_id: Mapped[str] = mapped_column(String, ForeignKey("novels.id"))
    name: Mapped[str] = mapped_column(String)
    data_json: Mapped[dict] = mapped_column(JSON, default=dict)  # full Character model dump
    updated_at: Mapped[float] = mapped_column(Float, default=time.time, onupdate=time.time)

    novel: Mapped["Novel"] = relationship(back_populates="characters")


class Revision(Base):
    __tablename__ = "revisions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    novel_id: Mapped[str] = mapped_column(String, ForeignKey("novels.id"))
    chapter_number: Mapped[int] = mapped_column(Integer)
    parent_version: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text, default="")
    user_feedback: Mapped[str] = mapped_column(Text, default="")
    quality_scores_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

    novel: Mapped["Novel"] = relationship(back_populates="revisions")


class Feedback(Base):
    __tablename__ = "feedback"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    novel_id: Mapped[str] = mapped_column(String, ForeignKey("novels.id"))
    text: Mapped[str] = mapped_column(Text)
    analysis_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

    novel: Mapped["Novel"] = relationship(back_populates="feedback")


class AgentRun(Base):
    """One row per agent-node execution, for observability (Section 30)."""
    __tablename__ = "agent_runs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    novel_id: Mapped[str] = mapped_column(String, ForeignKey("novels.id"))
    agent: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="success")
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

    novel: Mapped["Novel"] = relationship(back_populates="agent_runs")


class GenerationJob(Base):
    __tablename__ = "generation_jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    novel_id: Mapped[str] = mapped_column(ForeignKey("novels.id"), index=True)
    active_novel_id: Mapped[str | None] = mapped_column(String, unique=True)
    kind: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, index=True, default="queued")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    control: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    updated_at: Mapped[float] = mapped_column(Float, default=time.time, onupdate=time.time)


class SceneVersion(Base):
    __tablename__ = "scene_versions"

    scene_id: Mapped[str] = mapped_column(ForeignKey("scenes.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    prose: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class ReferenceDocument(Base):
    __tablename__ = "reference_documents"

    novel_id: Mapped[str] = mapped_column(ForeignKey("novels.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    filename: Mapped[str] = mapped_column(String)
    content_hash: Mapped[str] = mapped_column(String)
    chunks: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class ModelRequest(Base):
    __tablename__ = "model_requests"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(ForeignKey("generation_jobs.id"), index=True)
    agent: Mapped[str] = mapped_column(String)
    provider: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reserved_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String, default="started")
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class StoryBibleRow(Base):
    __tablename__ = "story_bibles"

    novel_id: Mapped[str] = mapped_column(ForeignKey("novels.id"), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)


class WorkspacePreferences(Base):
    __tablename__ = "workspace_preferences"

    owner: Mapped[str] = mapped_column(String, primary_key=True)
    values: Mapped[dict] = mapped_column(JSON, nullable=False)
