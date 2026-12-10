"""Project purge for an authorized project that has no unfinished jobs."""
from contextlib import ExitStack
from pathlib import Path
import shutil

from sqlalchemy import delete, select

from config.settings import CONFIG
from graph.checkpoints import get_checkpointer
from memory.documents import document_directory
from memory.factory import get_story_bible
from memory.jobs import active_job
from memory.project_locks import mutation_lock
from memory.sql_models import (
    Chapter, GenerationJob, ModelRequest, Novel, Project, ReferenceDocument, Scene, SceneVersion, StoryBibleRow,
)
from memory.sql_store import session_scope


def purge_project(project_id: str) -> None:
    with mutation_lock(project_id), ExitStack() as locks:
        with session_scope() as session:
            project = session.get(Project, project_id)
            if not project:
                raise LookupError("Project not found")
            novels = list(session.scalars(select(Novel).filter_by(project_id=project_id)))
        for novel in novels:
            locks.enter_context(mutation_lock(novel.id))
        if any(active_job(novel.id) for novel in novels):
            raise RuntimeError("Finish or cancel active jobs before deleting this project.")

        with get_checkpointer() as checkpoints, session_scope() as session:
            for novel in novels:
                bible = get_story_bible(novel.thread_id)
                bible.vector_store.delete_matching({"novel_id": novel.thread_id})
                checkpoints.delete_thread(novel.thread_id)
                bible.path.unlink(missing_ok=True)
                for folder in (document_directory(novel.thread_id),
                               Path(CONFIG["export"]["output_dir"]) / novel.thread_id):
                    if folder.is_dir():
                        shutil.rmtree(folder)
                owned_jobs = select(GenerationJob.id).where(GenerationJob.novel_id == novel.id)
                owned_scenes = select(Scene.id).join(Chapter).where(Chapter.novel_id == novel.id)
                session.execute(delete(ModelRequest).where(ModelRequest.job_id.in_(owned_jobs)))
                session.execute(delete(SceneVersion).where(SceneVersion.scene_id.in_(owned_scenes)))
                for table in (GenerationJob, ReferenceDocument, StoryBibleRow):
                    session.execute(delete(table).where(table.novel_id == novel.id))
                session.delete(session.get(Novel, novel.id))
            session.delete(session.get(Project, project_id))
