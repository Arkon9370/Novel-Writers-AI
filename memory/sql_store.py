"""
memory/sql_store.py
----------------------
Session factory + thin repository functions over memory/sql_models.py.
Accepts any SQLAlchemy URL (Postgres in production, SQLite for
tests/offline dev) via config.yaml's `database.url`, or the
DATABASE_URL environment variable (Section 37: config through env vars).
"""
from __future__ import annotations
import os
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine, event, select, update
from sqlalchemy.orm import selectinload
from sqlalchemy.orm import sessionmaker, Session

from config.settings import CONFIG
from utils.resources import resource_path
from memory.sql_models import User, Project, Novel, Chapter, Scene, CharacterRow, Revision, Feedback, AgentRun, SceneVersion


def _database_url() -> str:
    return (
        os.environ.get("DATABASE_URL")
        or CONFIG.get("database", {}).get("url")
        or "sqlite:///./novel_writer.db"
    )


@lru_cache(maxsize=None)
def get_engine():
    url = _database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args, future=True, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine


@lru_cache(maxsize=None)
def get_session_factory():
    return sessionmaker(bind=get_engine(), expire_on_commit=False, future=True)


def init_db() -> None:
    from alembic import command
    from alembic.config import Config
    config = Config(str(resource_path("alembic.ini")))
    # Pass the path directly so percent signs in installation directories stay literal.
    config.set_main_option("script_location", str(resource_path("migrations")).replace("%", "%%"))
    with get_engine().begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


@contextmanager
def session_scope():
    session: Session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# ---------------------------------------------------------------- repos

def get_or_create_user(email: str) -> User:
    with session_scope() as s:
        user = s.query(User).filter_by(email=email).first()
        if user is None:
            user = User(email=email)
            s.add(user)
            s.flush()
        s.refresh(user)
        s.expunge(user)
        return user


def create_project(user_id: str, name: str) -> Project:
    with session_scope() as s:
        project = Project(user_id=user_id, name=name)
        s.add(project)
        s.flush()
        s.refresh(project)
        s.expunge(project)
        return project


def create_novel(project_id: str, thread_id: str, title: str = "") -> Novel:
    with session_scope() as s:
        novel = Novel(project_id=project_id, thread_id=thread_id, title=title, status="idle")
        s.add(novel)
        s.flush()
        s.refresh(novel)
        s.expunge(novel)
        return novel


def update_novel_status(novel_id: str, status: str, title: str | None = None,
                         specification_json: dict | None = None, outline_json: dict | None = None) -> None:
    with session_scope() as s:
        novel = s.get(Novel, novel_id)
        if novel is None:
            return
        novel.status = status
        if title is not None:
            novel.title = title
        if specification_json is not None:
            novel.specification_json = specification_json
        if outline_json is not None:
            novel.outline_json = outline_json


def get_novel(novel_id: str) -> Novel | None:
    with session_scope() as s:
        novel = s.get(Novel, novel_id)
        if novel is None:
            return None
        s.expunge(novel)
        return novel


def get_novel_by_thread(thread_id: str) -> Novel | None:
    with session_scope() as s:
        novel = s.query(Novel).filter_by(thread_id=thread_id).first()
        if novel is None:
            return None
        s.expunge(novel)
        return novel


def upsert_chapter_scene(novel_id: str, chapter_number: int, chapter_title: str, chapter_objective: str,
                          scene_number: int, prose: str, word_count: int, quality_overall: float = 0.0,
                          quality_status: str = "") -> Scene:
    with session_scope() as s:
        chapter = s.query(Chapter).filter_by(novel_id=novel_id, number=chapter_number).first()
        if chapter is None:
            chapter = Chapter(novel_id=novel_id, number=chapter_number, title=chapter_title, objective=chapter_objective)
            s.add(chapter)
            s.flush()

        scene = s.query(Scene).filter_by(chapter_id=chapter.id, number=scene_number).first()
        if scene is None:
            scene = Scene(chapter_id=chapter.id, number=scene_number, version=1,
                          prose=prose, word_count=word_count, quality_overall=quality_overall,
                          quality_status=quality_status)
            s.add(scene)
            s.flush()
            s.add(SceneVersion(scene_id=scene.id, version=1, prose=prose, source="generation"))
        elif scene.prose != prose:
            _save_scene_version(s, scene, prose, "generation", quality_overall, quality_status)
        elif quality_status:
            scene.quality_overall, scene.quality_status = quality_overall, quality_status
        s.flush()
        s.refresh(scene)
        s.expunge(scene)
        return scene


def upsert_character(novel_id: str, name: str, data_json: dict) -> CharacterRow:
    with session_scope() as s:
        char = s.query(CharacterRow).filter_by(novel_id=novel_id, name=name).first()
        if char is None:
            char = CharacterRow(novel_id=novel_id, name=name, data_json=data_json)
            s.add(char)
        else:
            char.data_json = data_json
        s.flush()
        s.refresh(char)
        s.expunge(char)
        return char


def record_revision(novel_id: str, chapter_number: int, version: int, parent_version: int,
                     reason: str, user_feedback: str, quality_scores_json: dict) -> Revision:
    with session_scope() as s:
        rev = Revision(
            novel_id=novel_id, chapter_number=chapter_number, version=version,
            parent_version=parent_version, reason=reason, user_feedback=user_feedback,
            quality_scores_json=quality_scores_json,
        )
        s.add(rev)
        s.flush()
        s.refresh(rev)
        s.expunge(rev)
        return rev


def record_feedback(novel_id: str, text: str, analysis_json: dict) -> Feedback:
    with session_scope() as s:
        fb = Feedback(novel_id=novel_id, text=text, analysis_json=analysis_json)
        s.add(fb)
        s.flush()
        s.refresh(fb)
        s.expunge(fb)
        return fb


def record_agent_run(novel_id: str, agent: str, status: str, duration_ms: float, error: str = "") -> None:
    with session_scope() as s:
        s.add(AgentRun(novel_id=novel_id, agent=agent, status=status, duration_ms=duration_ms, error=error))


def list_chapters_with_scenes(novel_id: str) -> list[dict]:
    with session_scope() as s:
        chapters = s.scalars(
            select(Chapter).where(Chapter.novel_id == novel_id)
            .order_by(Chapter.number).options(selectinload(Chapter.scenes))
        ).all()
        return [{
            "id": ch.id, "number": ch.number, "title": ch.title, "objective": ch.objective,
            "scenes": [_scene_data(sc) for sc in sorted(ch.scenes, key=lambda sc: sc.number)],
        } for ch in chapters]


def _scene_data(scene: Scene) -> dict:
    return {"id": scene.id, "number": scene.number, "prose": scene.prose,
            "word_count": scene.word_count, "quality_overall": scene.quality_overall,
            "quality_status": scene.quality_status, "version": scene.version}


def _save_scene_version(session: Session, scene: Scene, prose: str, source: str, quality: float = 0,
                        quality_status: str = "") -> None:
    current_version = scene.version
    new_version = current_version + 1
    previous_prose = scene.prose
    if session.execute(update(Scene).where(Scene.id == scene.id, Scene.version == current_version).values(
        version=new_version, prose=prose, word_count=len(prose.split()), quality_overall=quality,
        quality_status=quality_status,
    )).rowcount != 1:
        raise RuntimeError("Scene changed. Reload the latest version.")
    if session.get(SceneVersion, (scene.id, current_version)) is None:
        session.add(SceneVersion(scene_id=scene.id, version=current_version, prose=previous_prose, source="legacy"))
    session.add(SceneVersion(scene_id=scene.id, version=new_version, prose=prose, source=source))


def scene_for_novel(session: Session, novel_id: str, scene_id: str) -> Scene:
    scene = session.scalar(select(Scene).join(Chapter).where(Scene.id == scene_id, Chapter.novel_id == novel_id))
    if scene is None:
        raise LookupError("Scene not found")
    return scene


def edit_scene(novel_id: str, scene_id: str, prose: str | None, version: int, restore: int | None = None) -> dict:
    with session_scope() as session:
        scene = scene_for_novel(session, novel_id, scene_id)
        if scene.version != version:
            raise RuntimeError("Scene changed. Reload the latest version.")
        if restore is not None:
            previous = session.get(SceneVersion, (scene.id, restore))
            if previous is None:
                raise LookupError("Version not found")
            prose = previous.prose
        if scene.prose != prose:
            _save_scene_version(session, scene, prose, "restore" if restore else "manual")
        return _scene_data(scene)


def list_scene_versions(novel_id: str, scene_id: str) -> list[dict]:
    with session_scope() as session:
        scene = scene_for_novel(session, novel_id, scene_id)
        versions = session.scalars(select(SceneVersion).filter_by(scene_id=scene.id)
                                  .order_by(SceneVersion.version.desc())).all()
        items = [{"version": v.version, "prose": v.prose, "source": v.source, "created_at": v.created_at}
                 for v in versions]
        return items or [{"version": scene.version, "prose": scene.prose, "source": "legacy"}]
