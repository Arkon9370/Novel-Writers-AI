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
                from memory.factory import get_story_bible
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
                    chapters_before = len(snapshot_before.values.get("completed_scenes", {}))
                    for event in pipeline2.stream(None, config=config):
                        observe(event)
                    final_state = pipeline2.get_state(config).values
                    chapters_after = len(final_state.get("completed_scenes", {}))
                    checkpoint_recovered = (
                        final_state.get("workflow_status") == "done"
                        and chapters_after >= chapters_before
                    )
            else:
                for event in pipeline.stream(state, config=config):
                    observe(event)
                final_state = pipeline.get_state(config).values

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

                if not target_chapters:
                    agent_failures.append("feedback_analyzer_targeted_no_chapters")
                if not in_scope_keys:
                    agent_failures.append("feedback_target_chapters_not_found_in_novel")
                if out_of_scope_keys and not out_of_scope_untouched:
                    agent_failures.append("feedback_modified_out_of_scope_chapters")
                final_state = updated

            task_success = (
                final_state.get("workflow_status") == "done"
                and len(final_state.get("completed_scenes", {})) > 0
                and not agent_failures
            )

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
    if quality_scores:
        novel_metrics = NovelMetrics(task_id=task_id, chapters_generated=chapters_generated, **_quality_avgs(quality_scores))
    elif chapters_generated:
        novel_metrics = NovelMetrics(task_id=task_id, chapters_generated=chapters_generated)

    return BenchmarkResult(
        task_id=task_id, category=task["category"], description=task["description"],
        agent=AgentMetrics(
            task_id=task_id, task_success=task_success,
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
