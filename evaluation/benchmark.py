"""
evaluation/benchmark.py
--------------------------
Runs the tasks in evaluation/datasets/benchmark_tasks.json against the
real LangGraph pipeline (build_compiled_graph + checkpointer), the real
ingestion pipeline for reference-document tasks, real selective
regeneration for revision tasks, and a real simulated-crash-and-resume
for the resilience task. Every number in the resulting report comes from
an actual pipeline execution -- nothing here is a placeholder or
estimate.

A task passes only when every named check holds. The checks cover workflow
behaviour. evaluation/quality.py measures retrieval and continuity accuracy.
"""
from __future__ import annotations
import json
import hashlib
from datetime import datetime, timezone
import time
import uuid
from pathlib import Path

from models.state import new_state
from llm.router import execution_mode, get_provider
from memory.factory import get_story_bible
from utils.metrics import ExecutionCounters, execution_counters
from graph.workflow import build_compiled_graph
from graph.checkpoints import get_checkpointer
from graph.regeneration import apply_feedback
from evaluation.metrics import AgentMetrics, NovelMetrics, SystemMetrics, BenchmarkResult, BenchmarkReport

_DATASET_PATH = Path(__file__).parent / "datasets" / "benchmark_tasks.json"


def load_tasks() -> list[dict]:
    return json.loads(_DATASET_PATH.read_text())


def _quality_avgs(quality_scores: list) -> dict[str, float]:
    if not quality_scores:
        return {}
    fields = ["plot_coherence", "character_consistency", "continuity", "pacing",
              "dialogue", "style_adherence", "factuality", "originality", "overall"]
    return {f"avg_{f}": sum(getattr(q, f) for q in quality_scores) / len(quality_scores) for f in fields}


def run_task(task: dict, thread_id: str | None = None) -> BenchmarkResult:
    task_id = task["id"]
    thread_id = thread_id or f"bench-{task_id}-{uuid.uuid4().hex[:6]}"
    start = time.time()

    agent_failures: list[str] = []
    node_count = 0
    quality_scores = []
    checkpoint_recovered = None
    checks: dict[str, bool] = {}
    final_state = None
    counters = ExecutionCounters()
    token = execution_counters.set(counters)

    def observe(event):
        nonlocal node_count
        node = next(iter(event))
        node_count += 1
        node_state = event[node]
        if node == "quality_judge" and node_state.get("quality_score"):
            quality_scores.append(node_state["quality_score"])
        return node

    try:
        with get_checkpointer() as checkpointer:
            pipeline = build_compiled_graph(checkpointer=checkpointer)
            state = new_state({"project_id": "benchmark", "novel_id": thread_id})
            state["raw_prompt"] = task["prompt"]
            state["overrides"] = {"chapter_count": task.get("chapter_count")} if task.get("chapter_count") else {}

            # reference-document tasks: ingest before generation
            if task.get("reference_files"):
                from ingestion.pipeline import ingest_file
                bible = get_story_bible(thread_id)
                doc_ids = []
                for fname in task["reference_files"]:
                    src = Path(__file__).parent / "datasets" / fname
                    result = ingest_file(src, bible, source_label=fname)
                    if result["status"] == "success":
                        doc_ids.append(result["document_id"])
                    else:
                        agent_failures.append(f"ingestion_failed:{fname}:{result.get('error')}")
                state["overrides"]["reference_document_ids"] = doc_ids

            config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 300}

            crash_after = task.get("simulate_crash_after_node")
            if crash_after:
                for event in pipeline.stream(state, config=config):
                    if observe(event) == crash_after:
                        break
                # fresh checkpointer instance simulates a new process resuming
                with get_checkpointer() as checkpointer2:
                    pipeline2 = build_compiled_graph(checkpointer=checkpointer2)
                    snapshot_before = pipeline2.get_state(config)
                    saved = dict(snapshot_before.values.get("completed_scenes", {}))
                    resumed_nodes = [observe(event) for event in pipeline2.stream(None, config=config)]
                    final_state = pipeline2.get_state(config).values
                    after = final_state.get("completed_scenes", {})
                    checks["saved_work_existed_at_crash"] = bool(saved)
                    checks["saved_scenes_unchanged"] = all(after.get(key) == scene for key, scene in saved.items())
                    checks["planning_not_repeated"] = "story_architect" not in resumed_nodes
                    checkpoint_recovered = final_state.get("workflow_status") == "done" and all(checks.values())
            else:
                for event in pipeline.stream(state, config=config):
                    observe(event)
                final_state = pipeline.get_state(config).values

            scenes = final_state.get("completed_scenes", {})
            if task.get("chapter_count"):
                checks["requested_chapters_written"] = (
                    {int(key.split(".")[0]) for key in scenes} == set(range(1, task["chapter_count"] + 1)))
            checks["every_scene_judged"] = bool(scenes) and all(scene.quality_status for scene in scenes.values())
            checks["protagonist_and_antagonist_distinct"] = len(
                {profile.name for profile in final_state.get("characters", {}).values()}) >= 2
            recorded = get_story_bible(thread_id).snapshot()["scenes"]
            checks["story_bible_covers_every_scene"] = set(recorded) == set(scenes)
            if task.get("reference_files"):
                checks["reference_passage_cited"] = any(
                    item.kind == "retrieved" and item.source in task["reference_files"]
                    for item in final_state.get("research_context", []))
                checks["retrieved_through_mcp"] = counters.tool_calls_succeeded > 0

            if task.get("feedback"):
                before_scenes = dict(final_state.get("completed_scenes", {}))
                updated = apply_feedback(final_state, task["feedback"])
                after_scenes = updated.get("completed_scenes", {})
                analysis = updated.get("_last_feedback_analysis", {})
                target_chapters = set(analysis.get("target_chapters", []))

                out_of_scope_keys = [k for k in before_scenes if int(k.split(".")[0]) not in target_chapters]
                out_of_scope_untouched = all(
                    k in after_scenes and after_scenes[k] == before_scenes[k] for k in out_of_scope_keys
                )
                in_scope_keys = [k for k in before_scenes if int(k.split(".")[0]) in target_chapters]

                checks["feedback_targets_named_chapter"] = sorted(target_chapters) == task["feedback_chapters"]
                checks["targeted_scenes_rewritten"] = bool(in_scope_keys) and all(
                    after_scenes[key].prose != before_scenes[key].prose for key in in_scope_keys)
                checks["other_scenes_unchanged"] = bool(out_of_scope_keys) and out_of_scope_untouched
                final_state = updated

            checks["workflow_finished"] = final_state.get("workflow_status") == "done"
            agent_failures += [name for name, passed in checks.items() if not passed]
            task_success = not agent_failures

    except Exception as exc:
        elapsed = time.time() - start
        return BenchmarkResult(
            task_id=task_id, category=task["category"], description=task["description"],
            agent=AgentMetrics(task_id=task_id, task_success=False, agent_failures=[type(exc).__name__],
                                total_latency_seconds=elapsed, node_count=node_count),
            system=SystemMetrics(task_id=task_id, generation_time_seconds=elapsed),
            error=type(exc).__name__,
        )
    finally:
        execution_counters.reset(token)

    elapsed = time.time() - start
    chapters_generated = len({key.split(".")[0] for key in final_state.get("completed_scenes", {})})

    novel_metrics = None
    if quality_scores and execution_mode() != "demo":
        novel_metrics = NovelMetrics(task_id=task_id, chapters_generated=chapters_generated, **_quality_avgs(quality_scores))
    elif chapters_generated:
        novel_metrics = NovelMetrics(task_id=task_id, chapters_generated=chapters_generated)

    return BenchmarkResult(
        task_id=task_id, category=task["category"], description=task["description"],
        agent=AgentMetrics(
            task_id=task_id, task_success=task_success, checks=checks,
            tool_calls_attempted=counters.tool_calls_attempted, tool_calls_succeeded=counters.tool_calls_succeeded,
            agent_failures=agent_failures, total_latency_seconds=elapsed, node_count=node_count,
        ),
        novel=novel_metrics,
        system=SystemMetrics(
            task_id=task_id, generation_time_seconds=elapsed,
            llm_calls=counters.llm_calls, revision_count=counters.revision_count,
            checkpoint_recovered=checkpoint_recovered,
        ),
    )


def run_benchmark(task_ids: list[str] | None = None) -> BenchmarkReport:
    tasks = load_tasks()
    if task_ids:
        tasks = [t for t in tasks if t["id"] in task_ids]
    results = [run_task(t) for t in tasks]
    selected = {}
    for role in ("planning", "writing", "criticism", "classification"):
        provider = get_provider(role)
        selected[role] = getattr(provider, "model", type(provider).__name__)
    return BenchmarkReport(results=results, mode=execution_mode(), models=selected,
                           dataset_sha256=hashlib.sha256(_DATASET_PATH.read_bytes()).hexdigest(),
                           executed_at=datetime.now(timezone.utc).isoformat())
