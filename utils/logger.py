"""
utils/logger.py
------------------
Console logging via `rich`, in the same style as both source projects.
Kept deliberately thin: `observability/logger.py` (M4/M5) will extend
this with structured JSON events (run_id, agent, latency, token usage)
without changing this module's call sites.
"""
from rich.console import Console

console = Console()


def info(msg: str) -> None:
    console.print(f"[bold cyan]i[/bold cyan]  {msg}")


def success(msg: str) -> None:
    console.print(f"[bold green]OK[/bold green]  {msg}")


def warn(msg: str) -> None:
    console.print(f"[bold yellow]![/bold yellow]  {msg}")


def error(msg: str) -> None:
    console.print(f"[bold red]X[/bold red]  {msg}")
