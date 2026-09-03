"""
tests/test_m4_features.py
----------------------------
Milestone-4 tests: the 5-critic chain, Feedback Analyzer classification,
checkpoint-based crash recovery, and selective (single-chapter) regeneration.
"""
from __future__ import annotations
import shutil
import tempfile
from pathlib import Path

import pytest

from models.state import new_state
from models.novel import FeedbackAnalysis
from graph.workflow import build_compiled_graph
from agents.feedback_analyzer import run_feedback_analyzer


@pytest.fixture
def checkpoint_env(monkeypatch):
    """
    Point checkpointing/story-bible storage at a temp dir via config
    overrides -- NOT monkeypatch.chdir, since the MCP client spawns
    server subprocesses with `python -m mcp_servers.<name>.server`,
    which requires staying in the project's working directory to be
    importable.
    """
    tmp_dir = tempfile.mkdtemp()
    from config.settings import CONFIG
    monkeypatch.setitem(CONFIG.setdefault("checkpointing", {}), "sqlite_path", str(Path(tmp_dir) / "checkpoints.sqlite"))
    monkeypatch.setitem(CONFIG.setdefault("story_bible", {}), "storage_dir", str(Path(tmp_dir) / "story_bible"))
    monkeypatch.setitem(CONFIG.setdefault("vector_store", {}), "persist_directory", str(Path(tmp_dir) / "vector_store"))
    from memory.factory import get_story_bible, get_vector_store
    get_story_bible.cache_clear()
    get_vector_store.cache_clear()
    yield tmp_dir
    get_story_bible.cache_clear()
    get_vector_store.cache_clear()
    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_all_five_critics_run_per_scene(checkpoint_env):
    from graph.checkpoints import get_checkpointer
    with get_checkpointer() as cp:
        pipeline = build_compiled_graph(checkpointer=cp)
        state = new_state({"project_id": "t", "novel_id": "critics-test"})
        state["raw_prompt"] = "test"
        state["overrides"] = {}
        config = {"configurable": {"thread_id": "critics-test"}, "recursion_limit": 100}

        seen_critics = set()
        for event in pipeline.stream(state, config=config):
            node = list(event.keys())[0]
            if node.endswith("_critic") or node == "fact_checker":
                seen_critics.add(node)

        assert seen_critics == {
            "continuity_critic", "character_critic", "style_critic", "plot_critic", "fact_checker",
        }


def test_feedback_analyzer_extracts_chapter_reference():
    state = new_state({"project_id": "t", "novel_id": "n"})
    from models.novel import NovelSpecification, StoryOutline, ChapterOutline
    state["novel_specification"] = NovelSpecification(title="X", genre="fantasy")
    state["story_outline"] = StoryOutline(
        premise="p", central_conflict="c", ending="e",
        chapters=[ChapterOutline(number=1, title="A", objective="o1"),
                  ChapterOutline(number=2, title="B", objective="o2")],
    )
    state["characters"] = {}

    analysis = run_feedback_analyzer(state, "Chapter 2 contradicts something in Chapter 1.")
    assert isinstance(analysis, FeedbackAnalysis)
    assert 2 in analysis.target_chapters


def test_checkpoint_crash_recovery_resumes_without_restarting(checkpoint_env):
    from graph.checkpoints import get_checkpointer

    with get_checkpointer() as cp:
        pipeline = build_compiled_graph(checkpointer=cp)
        state = new_state({"project_id": "t", "novel_id": "crash-test"})
        state["raw_prompt"] = "test crash recovery"
        state["overrides"] = {}
        config = {"configurable": {"thread_id": "crash-test"}, "recursion_limit": 300}

        # simulate a crash: stop after the scene_planner for chapter 1,
        # before the Writer ever runs
        steps = 0
        for event in pipeline.stream(state, config=config):
            steps += 1
            if list(event.keys())[0] == "scene_planner":
                break

    # fresh checkpointer/connection, as a new process would create
    with get_checkpointer() as cp:
        pipeline = build_compiled_graph(checkpointer=cp)
        config = {"configurable": {"thread_id": "crash-test"}, "recursion_limit": 300}

        snapshot = pipeline.get_state(config)
        assert snapshot.next == ("writer",)  # confirms it resumes mid-chapter, not from scratch
        assert len(snapshot.values.get("completed_scenes", {})) == 0

        final_state = pipeline.invoke(None, config=config)
        assert final_state["workflow_status"] == "done"
        assert len(final_state["completed_scenes"]) == len(final_state["story_outline"].chapters)


def test_resuming_a_completed_thread_is_idempotent(checkpoint_env):
    from graph.checkpoints import get_checkpointer

    with get_checkpointer() as cp:
        pipeline = build_compiled_graph(checkpointer=cp)
        state = new_state({"project_id": "t", "novel_id": "done-test"})
        state["raw_prompt"] = "test"
        state["overrides"] = {}
        config = {"configurable": {"thread_id": "done-test"}, "recursion_limit": 300}
        first = pipeline.invoke(state, config=config)
        assert first["workflow_status"] == "done"

        snapshot = pipeline.get_state(config)
        assert snapshot.values["workflow_status"] == "done"
        assert snapshot.next == ()  # nothing left to resume


def test_selective_regeneration_touches_only_target_chapter(checkpoint_env):
    from graph.checkpoints import get_checkpointer
    from graph.regeneration import apply_feedback

    with get_checkpointer() as cp:
        pipeline = build_compiled_graph(checkpointer=cp)
        state = new_state({"project_id": "t", "novel_id": "selective-test"})
        state["raw_prompt"] = "test"
        state["overrides"] = {}
        config = {"configurable": {"thread_id": "selective-test"}, "recursion_limit": 300}
        first = pipeline.invoke(state, config=config)
        assert len(first["completed_scenes"]) >= 2

        before = dict(first["completed_scenes"])
        updated = apply_feedback(first, "Chapter 2 feels flat, make it more menacing.")

        # untouched chapters are byte-identical SceneOutput objects
        for key in before:
            if key != "2.1":
                assert before[key] == updated["completed_scenes"][key], f"{key} was unexpectedly modified"

        assert updated["_last_feedback_analysis"]["target_chapters"] == [2]
        assert updated["workflow_status"] == "done"
