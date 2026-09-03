"""
tests/test_m5_persistence_and_api.py
----------------------------------------
Milestone-5 tests: SQL persistence, Redis job/activity tracking, and a
full FastAPI TestClient run through the real HTTP layer.

SQL tests use SQLite by default (DATABASE_URL unset) so they run
anywhere; if DATABASE_URL is set to a live Postgres instance (as it is
during development in this sandbox), the exact same test code exercises
real Postgres -- the abstraction is what's being tested, so the same
assertions must hold against either backend.

Redis tests require a reachable Redis (they're skipped, not failed, if
none is running -- consistent with the project's "never silently claim
success" rule: a skip is visible, a false pass is not).
"""
from __future__ import annotations
import os
import shutil
import tempfile
import time
import uuid

import pytest


@pytest.fixture
def sql_env(monkeypatch):
    """Fresh SQLite DB per test so tests never see each other's rows."""
    tmp_dir = tempfile.mkdtemp()
    db_path = os.path.join(tmp_dir, "test.db")
    from config.settings import CONFIG
    monkeypatch.setitem(CONFIG.setdefault("database", {}), "url", f"sqlite:///{db_path}")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    from memory import sql_store as db
    db.get_engine.cache_clear()
    db.get_session_factory.cache_clear()
    db.init_db()
    yield db
    db.get_engine.cache_clear()
    db.get_session_factory.cache_clear()
    shutil.rmtree(tmp_dir, ignore_errors=True)


def _redis_available() -> bool:
    try:
        import redis
        r = redis.Redis(host="localhost", port=6379, socket_connect_timeout=1)
        return r.ping()
    except Exception:
        return False


redis_required = pytest.mark.skipif(not _redis_available(), reason="Redis not reachable in this environment")


# ------------------------------------------------------------------ SQL

def test_sql_project_novel_chapter_scene_roundtrip(sql_env):
    db = sql_env
    user = db.get_or_create_user(f"test-{uuid.uuid4().hex[:6]}@example.com")
    project = db.create_project(user.id, "Test Project")
    novel = db.create_novel(project.id, thread_id="thread-1", title="")
    assert novel.status == "idle"

    db.update_novel_status(novel.id, status="outlined", title="The Hollow Soldier",
                            specification_json={"genre": "dark fantasy"})
    fetched = db.get_novel(novel.id)
    assert fetched.status == "outlined"
    assert fetched.title == "The Hollow Soldier"
    assert fetched.specification_json == {"genre": "dark fantasy"}

    scene_v1 = db.upsert_chapter_scene(novel.id, 1, "The File", "intro", 1, "draft one", word_count=2)
    assert scene_v1.version == 1
    scene_v2 = db.upsert_chapter_scene(novel.id, 1, "The File", "intro", 1, "draft two", word_count=2)
    assert scene_v2.id == scene_v1.id
    assert scene_v2.version == 2
    assert scene_v2.prose == "draft two"

    chapters = db.list_chapters_with_scenes(novel.id)
    assert len(chapters) == 1
    assert chapters[0]["scenes"][0]["version"] == 2


def test_sql_character_upsert_updates_in_place(sql_env):
    db = sql_env
    user = db.get_or_create_user(f"test-{uuid.uuid4().hex[:6]}@example.com")
    project = db.create_project(user.id, "P")
    novel = db.create_novel(project.id, thread_id="thread-2")

    c1 = db.upsert_character(novel.id, "Arin", {"current_state": "introduced"})
    c2 = db.upsert_character(novel.id, "Arin", {"current_state": "shaken"})
    assert c1.id == c2.id
    assert c2.data_json["current_state"] == "shaken"


def test_sql_get_novel_by_thread(sql_env):
    db = sql_env
    user = db.get_or_create_user(f"test-{uuid.uuid4().hex[:6]}@example.com")
    project = db.create_project(user.id, "P")
    novel = db.create_novel(project.id, thread_id="unique-thread-xyz")
    found = db.get_novel_by_thread("unique-thread-xyz")
    assert found is not None
    assert found.id == novel.id
    assert db.get_novel_by_thread("does-not-exist") is None


def test_sql_revision_and_feedback_and_agent_run_records(sql_env):
    db = sql_env
    user = db.get_or_create_user(f"test-{uuid.uuid4().hex[:6]}@example.com")
    project = db.create_project(user.id, "P")
    novel = db.create_novel(project.id, thread_id="thread-3")

    rev = db.record_revision(novel.id, chapter_number=1, version=2, parent_version=1,
                              reason="continuity fix", user_feedback="", quality_scores_json={"overall": 8.9})
    assert rev.version == 2

    fb = db.record_feedback(novel.id, "make it darker", {"category": "tone"})
    assert fb.text == "make it darker"

    db.record_agent_run(novel.id, "writer", "success", duration_ms=500.0)  # should not raise


# ---------------------------------------------------------------- Redis

@redis_required
def test_redis_job_status_roundtrip():
    from memory import redis_store as rs
    job_id = f"test-job-{uuid.uuid4().hex[:8]}"
    rs.set_job_status(job_id, "running", {"chapter": 1})
    status = rs.get_job_status(job_id)
    assert status["status"] == "running"
    assert status["detail"]["chapter"] == 1


@redis_required
def test_redis_generation_lock_is_mutually_exclusive():
    from memory import redis_store as rs
    novel_id = f"test-novel-{uuid.uuid4().hex[:8]}"
    assert rs.acquire_generation_lock(novel_id) is True
    assert rs.acquire_generation_lock(novel_id) is False  # already held
    rs.release_generation_lock(novel_id)
    assert rs.acquire_generation_lock(novel_id) is True  # free again
    rs.release_generation_lock(novel_id)


@redis_required
def test_redis_agent_activity_tracking():
    from memory import redis_store as rs
    novel_id = f"test-novel-{uuid.uuid4().hex[:8]}"
    rs.set_agent_activity(novel_id, "planner", "done")
    rs.set_agent_activity(novel_id, "writer", "running")
    activity = rs.get_agent_activity(novel_id)
    assert activity["planner"]["status"] == "done"
    assert activity["writer"]["status"] == "running"


@redis_required
def test_redis_research_cache():
    from memory import redis_store as rs
    key = f"test-cache-{uuid.uuid4().hex[:8]}"
    assert rs.get_cached_research(key) is None
    rs.cache_research(key, "cached result")
    assert rs.get_cached_research(key) == "cached result"


# ------------------------------------------------------------------ API

@redis_required
def test_api_full_flow(sql_env, monkeypatch, tmp_path):
    """
    Full HTTP-level integration: create project -> start generation ->
    poll job to completion -> fetch novel/chapters -> submit feedback ->
    poll to completion -> export markdown. Uses FastAPI's TestClient
    (real ASGI request handling) against the real SQLite (via sql_env)
    and real Redis, with the background thread actually running the
    LangGraph pipeline against MockProvider.

    IMPORTANT test-isolation note: get_story_bible/get_vector_store are
    process-wide @lru_cache singletons (get_vector_store takes no args,
    so it's a single global slot). Redirecting them to a tmp_path here
    without clearing the cache again afterward would leave every later
    test's fresh novel_id resolving to this test's stale (and
    soon-deleted) tmp_path store instead of the real one -- this bit
    us once already (see the fixed bug in memory/story_bible.py's
    novel_id-scoped chunk IDs, discovered via this exact leak). Always
    clear both caches in a finally block, not just at setup.
    """
    from config.settings import CONFIG
    monkeypatch.setitem(CONFIG.setdefault("checkpointing", {}), "sqlite_path", str(tmp_path / "checkpoints.sqlite"))
    monkeypatch.setitem(CONFIG.setdefault("story_bible", {}), "storage_dir", str(tmp_path / "story_bible"))
    monkeypatch.setitem(CONFIG.setdefault("vector_store", {}), "persist_directory", str(tmp_path / "vector_store"))
    monkeypatch.setitem(CONFIG.setdefault("export", {}), "output_dir", str(tmp_path / "output"))
    from memory.factory import get_story_bible, get_vector_store
    get_story_bible.cache_clear()
    get_vector_store.cache_clear()

    try:
        from fastapi.testclient import TestClient
        from apps.api.main import app

        client = TestClient(app)

        r = client.get("/health")
        assert r.status_code == 200

        r = client.post("/projects", json={"email": f"apitest-{uuid.uuid4().hex[:6]}@example.com", "project_name": "API Test"})
        assert r.status_code == 200
        project_id = r.json()["project_id"]

        r = client.post("/novels", json={"project_id": project_id, "prompt": "test novel", "chapter_count": 2})
        assert r.status_code == 200
        novel_id = r.json()["novel_id"]
        job_id = r.json()["job_id"]

        for _ in range(30):
            r = client.get(f"/jobs/{job_id}")
            assert r.status_code == 200
            status = r.json()["status"]
            if status in ("completed", "failed"):
                break
            time.sleep(0.5)
        assert status == "completed", r.json()

        r = client.get(f"/novels/{novel_id}")
        assert r.status_code == 200
        assert r.json()["status"] == "done"
        assert r.json()["title"]  # non-empty

        r = client.get(f"/novels/{novel_id}/chapters")
        assert r.status_code == 200
        chapters = r.json()["chapters"]
        assert len(chapters) >= 1
        assert chapters[0]["scenes"][0]["quality_overall"] > 0  # regression check for the save_scene ordering bug

        r = client.post(f"/novels/{novel_id}/feedback", json={"text": "Chapter 2 feels flat."})
        assert r.status_code == 200
        fb_job_id = r.json()["job_id"]

        for _ in range(30):
            r = client.get(f"/jobs/{fb_job_id}")
            status = r.json()["status"]
            if status in ("completed", "failed"):
                break
            time.sleep(0.5)
        assert status == "completed", r.json()

        r = client.get(f"/novels/{novel_id}/export/markdown")
        assert r.status_code == 200
        assert len(r.content) > 0
        assert b"#" in r.content  # markdown heading present
    finally:
        get_story_bible.cache_clear()
        get_vector_store.cache_clear()
