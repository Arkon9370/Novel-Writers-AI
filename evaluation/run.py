"""
evaluation/run.py
--------------------
CLI: python -m evaluation.run [task_id ...]

Runs the benchmark (all tasks, or the given task ids) against the real
pipeline and writes a timestamped JSON + Markdown report to
evaluation/results/.
"""
from __future__ import annotations
import sys
from rich.console import Console

from evaluation.benchmark import run_benchmark
from evaluation.report import save_report

console = Console()


def main() -> None:
    task_ids = sys.argv[1:] or None
    console.print(f"[bold magenta]Running workflow checks[/bold magenta]" + (f" ({task_ids})" if task_ids else " (all tasks)"))

    report = run_benchmark(task_ids)

    for r in report.results:
        status = "[green]PASS[/green]" if r.agent.task_success else "[red]FAIL[/red]"
        console.print(f"  {status}  {r.task_id:25s} {r.agent.total_latency_seconds:6.2f}s  {r.agent.agent_failures}")

    json_path, md_path = save_report(report)
    console.print(f"\n[bold]Tasks with every check passing:[/bold] {report.task_success_rate:.0%}")
    console.print(f"[bold]Avg latency:[/bold] {report.avg_latency_seconds:.2f}s")
    if report.avg_overall_quality is not None:
        console.print(f"[bold]Self-assessed quality:[/bold] {report.avg_overall_quality:.2f}/10")
    console.print(f"\n📄 JSON: {json_path}")
    console.print(f"📄 Markdown: {md_path}")


if __name__ == "__main__":
    main()
