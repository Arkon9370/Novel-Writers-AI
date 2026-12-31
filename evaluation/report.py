"""
evaluation/report.py
-----------------------
Renders a BenchmarkReport as Markdown (for the README/portfolio writeup)
and saves the raw JSON alongside it for programmatic use.
"""
from __future__ import annotations
import os
import time
from pathlib import Path

from evaluation.metrics import BenchmarkReport

RESULTS_DIR = Path(os.environ.get("NOVEL_EVAL_DIR", Path(__file__).parent / "runs"))


def save_report(report: BenchmarkReport) -> tuple[str, str]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")

    json_path = RESULTS_DIR / f"report_{timestamp}.json"
    json_path.write_text(report.model_dump_json(indent=2))

    md_path = RESULTS_DIR / f"report_{timestamp}.md"
    md_path.write_text(render_markdown(report))

    return str(json_path), str(md_path)


def render_markdown(report: BenchmarkReport) -> str:
    lines = ["# Workflow Check Report", ""]
    lines.append(f"Executed {report.executed_at} in **{report.mode}** mode.")
    lines.append(f"Dataset SHA-256 `{report.dataset_sha256}`.")
    lines.append("Model routes " + ", ".join(f"{role} · {model}" for role, model in report.models.items()))
    lines.append("")
    lines.append(f"**Tasks with every check passing:** {report.task_success_rate:.0%} ({sum(1 for r in report.results if r.agent.task_success)}/{len(report.results)})")
    lines.append(f"**Average latency:** {report.avg_latency_seconds:.2f}s per task")
    if report.avg_overall_quality is not None:
        lines.append(f"**Average self-assessed quality:** {report.avg_overall_quality:.2f}/10")
    lines.append("")
    lines.append(
        "> These checks show whether the workflow behaves correctly. They do not measure writing quality. "
        + ("Demo mode returns fixed text and scores, so this report leaves quality out. " if report.mode == "demo" else
           "The quality column is the configured model's opinion of its own drafts. ")
        + "Run `python -m evaluation.quality` for accuracy against labelled answers."
    )
    lines.append("")

    lines.append("## Results by task")
    lines.append("")
    lines.append("| Task | Category | Success | Chapters | Latency (s) | Overall Quality | Notes |")
    lines.append("|---|---|---|---|---|---|---|")
    for r in report.results:
        success = "✅" if r.agent.task_success else "❌"
        chapters = r.novel.chapters_generated if r.novel else "-"
        quality = f"{r.novel.avg_overall:.2f}" if r.novel and r.novel.avg_overall else "-"
        notes = "; ".join(r.agent.agent_failures) if r.agent.agent_failures else (r.error or "")
        if r.system.checkpoint_recovered is not None:
            notes = (notes + "; " if notes else "") + f"checkpoint_recovered={r.system.checkpoint_recovered}"
        lines.append(f"| {r.task_id} | {r.category} | {success} | {chapters} | {r.agent.total_latency_seconds:.2f} | {quality} | {notes} |")

    lines.append("")
    lines.append("## Per-task detail")
    for r in report.results:
        lines.append(f"\n### {r.task_id} ({r.category})")
        lines.append(f"{r.description}")
        lines.append(f"- Success: {r.agent.task_success}")
        lines.append(f"- Nodes executed: {r.agent.node_count}")
        lines.append(f"- Model calls: {r.system.llm_calls}")
        lines.append(f"- Revision count: {r.system.revision_count}")
        if r.agent.tool_calls_attempted:
            lines.append(f"- Tool call success rate: {r.agent.tool_call_success_rate:.0%}")
        lines.extend(f"- {name.replace('_', ' ').capitalize()}: {'passed' if passed else 'FAILED'}"
                     for name, passed in r.agent.checks.items())
        if r.novel and r.novel.avg_overall:
            lines.append(
                f"- Self-assessed quality: plot={r.novel.avg_plot_coherence:.1f} "
                f"character={r.novel.avg_character_consistency:.1f} "
                f"continuity={r.novel.avg_continuity:.1f} "
                f"pacing={r.novel.avg_pacing:.1f} "
                f"dialogue={r.novel.avg_dialogue:.1f} "
                f"style={r.novel.avg_style_adherence:.1f} "
                f"factuality={r.novel.avg_factuality:.1f} "
                f"originality={r.novel.avg_originality:.1f}"
            )
        if r.agent.agent_failures:
            lines.append(f"- Failures: {r.agent.agent_failures}")

    return "\n".join(lines)
