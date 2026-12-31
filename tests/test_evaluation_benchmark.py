"""
tests/test_evaluation_benchmark.py
--------------------------------------
Tests the evaluation benchmark suite itself: that it loads the dataset,
runs real tasks against the real pipeline, and produces metrics that
reflect what actually happened (not placeholders).
"""
from __future__ import annotations
import json
import shutil
import tempfile

import pytest

from evaluation.benchmark import load_tasks, run_task, run_benchmark
from evaluation.metrics import BenchmarkReport


def test_dataset_loads_and_has_required_fields():
    tasks = load_tasks()
    assert len(tasks) >= 5
    for t in tasks:
        assert {"id", "category", "description", "prompt"} <= t.keys()
    ids = [t["id"] for t in tasks]
    assert len(ids) == len(set(ids)), "task ids must be unique"


@pytest.fixture
def eval_env(monkeypatch):
    tmp_dir = tempfile.mkdtemp()
    from config.settings import CONFIG
    monkeypatch.setitem(CONFIG.setdefault("checkpointing", {}), "sqlite_path", tmp_dir + "/checkpoints.sqlite")
    monkeypatch.setitem(CONFIG.setdefault("story_bible", {}), "storage_dir", tmp_dir + "/story_bible")
    monkeypatch.setitem(CONFIG.setdefault("vector_store", {}), "persist_directory", tmp_dir + "/vector_store")
    monkeypatch.setitem(CONFIG.setdefault("export", {}), "output_dir", tmp_dir + "/output")
    # MCP servers run as subprocesses, so they must start again with this test's data directory.
    monkeypatch.setenv("NOVEL_DATA_DIR", tmp_dir)
    from mcp_servers.client import _close_all_clients
    _close_all_clients()
    from memory.factory import get_story_bible, get_vector_store
    get_story_bible.cache_clear()
    get_vector_store.cache_clear()
    try:
        yield tmp_dir
    finally:
        _close_all_clients()
        get_story_bible.cache_clear()
        get_vector_store.cache_clear()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def test_basic_novel_generation_task_succeeds(eval_env):
    tasks = {t["id"]: t for t in load_tasks()}
    result = run_task(tasks["basic_fantasy"])
    assert result.agent.task_success is True
    assert result.novel.chapters_generated == 3
    assert result.novel.avg_overall == 0, "fixed demo scores must not be reported as quality"
    assert result.system.generation_time_seconds > 0


def test_chapter_count_override_is_respected(eval_env):
    """Regression test for the MockProvider chapter-count bug found while
    building this benchmark: the outline mock originally ignored
    chapter_count entirely and always returned exactly 3 chapters."""
    tasks = {t["id"]: t for t in load_tasks()}
    task = {**tasks["basic_fantasy"], "chapter_count": 5}
    result = run_task(task)
    assert result.novel.chapters_generated == 5


def test_reference_document_task_ingests_and_retrieves(eval_env):
    tasks = {t["id"]: t for t in load_tasks()}
    result = run_task(tasks["with_reference_docs"])
    assert result.agent.task_success is True
    assert result.agent.checks["reference_passage_cited"]
    assert result.agent.checks["retrieved_through_mcp"]


def test_revision_workflow_targets_correct_chapter_and_leaves_others_untouched(eval_env):
    tasks = {t["id"]: t for t in load_tasks()}
    result = run_task(tasks["revision_workflow"])
    assert result.agent.task_success is True, result.agent.agent_failures
    assert result.agent.checks["targeted_scenes_rewritten"] and result.agent.checks["other_scenes_unchanged"]


def test_a_failed_check_fails_the_task(eval_env, monkeypatch):
    monkeypatch.setattr("evaluation.benchmark.apply_feedback", lambda state, _: {**state, "_last_feedback_analysis": {}})
    task = next(t for t in load_tasks() if t["id"] == "revision_workflow")
    result = run_task(task)
    assert result.agent.task_success is False
    assert "targeted_scenes_rewritten" in result.agent.agent_failures


def test_labelled_datasets_are_consistent():
    from evaluation.quality import DATASETS
    cases = json.loads((DATASETS / "continuity.json").read_text())
    assert all(case["contradiction"] is None or case["contradiction"] in case["scene"] for case in cases)
    data = json.loads((DATASETS / "retrieval.json").read_text())
    assert {question["answer"] for question in data["questions"]} <= {passage["id"] for passage in data["passages"]}


def test_checkpoint_recovery_task_actually_resumes(eval_env):
    tasks = {t["id"]: t for t in load_tasks()}
    result = run_task(tasks["checkpoint_recovery"])
    assert result.agent.task_success is True
    assert result.system.checkpoint_recovered is True


def test_report_aggregation_math(eval_env):
    tasks = load_tasks()[:2]
    report = run_benchmark([t["id"] for t in tasks])
    assert isinstance(report, BenchmarkReport)
    assert len(report.results) == 2
    assert 0.0 <= report.task_success_rate <= 1.0
    assert report.avg_latency_seconds >= 0.0


def test_render_and_save_report(eval_env):
    from evaluation.report import render_markdown, save_report
    report = run_benchmark(["basic_fantasy"])
    md = render_markdown(report)
    assert "basic_fantasy" in md
    assert "Tasks with every check passing" in md

    json_path, md_path = save_report(report)
    assert json.loads(open(json_path).read())["results"][0]["task_id"] == "basic_fantasy"
    assert "basic_fantasy" in open(md_path).read()
