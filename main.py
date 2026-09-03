"""
main.py
-------
CLI entry point for the Multi-Agent Novel Writer.

Usage:
    python main.py --prompt "A soldier discovers his memories are fake" --chapters 3
    python main.py --resume novel-1              # resume after a crash
    python main.py --feedback novel-1 "Make chapter 2 darker"
"""
from __future__ import annotations
import argparse
from rich.console import Console
from rich.rule import Rule

from models.state import new_state
from graph.workflow import build_compiled_graph
from graph.checkpoints import get_checkpointer

console = Console()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Multi-Agent Novel Writer")
    p.add_argument("--prompt", help="Free-text novel idea (starts a new novel)")
    p.add_argument("--chapters", type=int, default=None, help="Override chapter count")
    p.add_argument("--novel-id", default="novel-1", help="Novel/thread id (for checkpointing/resume)")
    p.add_argument("--resume", metavar="NOVEL_ID", help="Resume a novel from its last checkpoint")
    p.add_argument("--feedback", nargs=2, metavar=("NOVEL_ID", "TEXT"),
                    help="Apply feedback to a completed novel (selective regeneration)")
    return p.parse_args()


def _print_summary(final_state) -> None:
    console.print(Rule("[bold green]Done[/bold green]"))
    spec = final_state["novel_specification"]
    console.print(f"[bold]Title:[/bold] {spec.title}")
    console.print(f"[bold]Chapters written:[/bold] {len(final_state.get('completed_scenes', {}))}")
    for fmt, path in final_state.get("export_paths", {}).items():
        console.print(f"📄 {fmt}: {path}")


def main() -> None:
    args = parse_args()
    console.print(Rule("[bold magenta]Multi-Agent Novel Writer[/bold magenta]"))

    with get_checkpointer() as checkpointer:
        pipeline = build_compiled_graph(checkpointer=checkpointer)

        if args.feedback:
            novel_id, feedback_text = args.feedback
            config = {"configurable": {"thread_id": novel_id}}
            snapshot = pipeline.get_state(config)
            if not snapshot.values:
                console.print(f"[red]No checkpointed novel found for id '{novel_id}'.[/red]")
                return
            from graph.regeneration import apply_feedback
            updated = apply_feedback(snapshot.values, feedback_text)
            _print_summary(updated)
            return

        if args.resume:
            config = {"configurable": {"thread_id": args.resume}}
            snapshot = pipeline.get_state(config)
            if not snapshot.values:
                console.print(f"[red]No checkpoint found for '{args.resume}'.[/red]")
                return
            console.print(f"Resuming '{args.resume}' from status: {snapshot.values.get('workflow_status')}")
            if snapshot.values.get("workflow_status") == "done":
                # nothing left to resume -- report the already-completed state directly
                # rather than re-invoking a terminated graph (whose next-node queue is empty).
                _print_summary(snapshot.values)
            else:
                final_state = pipeline.invoke(None, config={**config, "recursion_limit": 300})
                _print_summary(final_state)
            return

        if not args.prompt:
            console.print("[red]--prompt is required for a new novel (or use --resume / --feedback).[/red]")
            return

        state = new_state({"project_id": "cli", "novel_id": args.novel_id})
        state["raw_prompt"] = args.prompt
        state["overrides"] = {"chapter_count": args.chapters} if args.chapters else {}

        config = {"configurable": {"thread_id": args.novel_id}, "recursion_limit": 300}
        final_state = pipeline.invoke(state, config=config)
        _print_summary(final_state)


if __name__ == "__main__":
    main()

