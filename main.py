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
import json
from pathlib import Path
import sys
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
    chapters = {key.split(".")[0] for key in final_state.get("completed_scenes", {})}
    console.print(f"[bold]Chapters written:[/bold] {len(chapters)}")
    for fmt, path in final_state.get("export_paths", {}).items():
        console.print(f"📄 {fmt}: {path}")


def _legacy_main() -> None:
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


def _commands():
    parser = argparse.ArgumentParser(description="Manage a Novel Writers workspace")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Check local dependencies and configured services")
    create = commands.add_parser("create", help="Create a project")
    create.add_argument("name")
    create.add_argument("--email", default="local@example.invalid")
    generate = commands.add_parser("generate", help="Generate a novel in an existing project")
    generate.add_argument("project")
    generate.add_argument("--prompt", required=True)
    generate.add_argument("--title")
    generate.add_argument("--chapters", type=int, default=3, choices=range(1, 101), metavar="1-100")
    generate.add_argument("--scenes", type=int, default=2, choices=range(1, 13), metavar="1-12")
    generate.add_argument("--review", action="store_true")
    status = commands.add_parser("status", help="Show a persisted generation job")
    status.add_argument("job")
    resume = commands.add_parser("resume", help="Resume a job or approve its current checkpoint")
    resume.add_argument("job")
    resume.add_argument("--approve", action="store_true")
    export = commands.add_parser("export", help="Export the current scene versions")
    export.add_argument("novel")
    export.add_argument("destination", type=Path)
    benchmark = commands.add_parser("benchmark", help="Run and save the evaluation benchmark")
    benchmark.add_argument("tasks", nargs="*")
    benchmark.add_argument("--live", action="store_true")
    token = commands.add_parser("token", help="Issue a 24-hour token for a project owner")
    token.add_argument("email")
    return parser


def _doctor() -> None:
    import os
    import platform
    import requests
    from config.settings import CONFIG
    from llm.router import execution_mode, get_provider
    from llm.provider import OllamaProvider
    from mcp_servers.client import get_client
    from memory.factory import get_vector_store
    from memory.redis_store import get_redis
    from memory.sql_store import init_db

    def check(label, operation):
        try:
            operation()
            print(f"{label} OK")
            return True
        except Exception as exc:
            print(f"{label} unavailable ({type(exc).__name__})")
            return False

    print(f"Python {platform.python_version()}")
    checked = [check("Database and migrations", init_db)]
    checked.append(check("Vector store", lambda: get_vector_store().count()))
    for setting, key in (("story_bible", "storage_dir"), ("export", "output_dir")):
        path = Path(CONFIG[setting][key])
        checked.append(check(setting, lambda: _check_directory(path)))
    if os.environ.get("REDIS_URL"):
        checked.append(check("Redis", lambda: get_redis().ping()))
    else:
        print("Redis optional; no REDIS_URL configured")
    print(f"Provider mode {execution_mode()}")

    def check_model():
        provider = get_provider("writing")
        if isinstance(provider, OllamaProvider):
            response = requests.get(f"{provider.base_url}/api/tags", timeout=3)
            response.raise_for_status()
            if not any(model["name"] == provider.model or model["name"] == f"{provider.model}:latest"
                       for model in response.json()["models"]):
                raise RuntimeError("Ollama model is missing")
    checked.append(check("Model configuration", check_model))
    for server in ("knowledge", "research", "story", "utility"):
        checked.append(check(f"MCP {server}", lambda: get_client(f"mcp_servers.{server}_server.server").list_tools()))
    if not all(checked):
        raise SystemExit(1)


def _check_directory(path: Path) -> None:
    from tempfile import NamedTemporaryFile
    path.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path):
        pass


def _run_command(args) -> None:
    from apps.api import service
    from apps.worker import drain_queue
    from memory import jobs, sql_store as db

    if args.command == "doctor":
        _doctor()
        return
    if args.command == "benchmark":
        import os
        from evaluation.run import main as benchmark
        if not args.live:
            os.environ["NOVEL_LLM_MODE"] = "demo"
        sys.argv[1:] = args.tasks
        benchmark()
        return
    db.init_db()
    if args.command == "create":
        user = db.get_or_create_user(args.email.strip().lower())
        project = db.create_project(user.id, args.name)
        print(json.dumps({"project_id": project.id, "name": project.name}))
    elif args.command == "generate":
        overrides = {"scenes_per_chapter": args.scenes}
        if args.title:
            overrides["title"] = args.title
        result = service.start_generation(args.project, args.prompt, args.chapters, overrides=overrides,
                                          approvals=["planning", "chapter"] if args.review else [], schedule=False)
        print(json.dumps(result), flush=True)
        drain_queue()
        _show_job(result["job_id"])
    elif args.command in {"status", "resume"}:
        if args.command == "resume":
            job = jobs.get_job(args.job)
            if job is None:
                raise LookupError("Job not found")
            if args.approve:
                jobs.control(job.id, "approve", job.detail.get("approval_id"))
            elif job.status == "paused":
                jobs.control(job.id, "resume")
            drain_queue()
        _show_job(args.job)
    elif args.command == "export":
        from exporters.manuscript import MIME_TYPES, language_code, render
        novel = db.get_novel(args.novel)
        chapters = db.list_chapters_with_scenes(args.novel)
        if not novel or not chapters:
            raise LookupError("No manuscript found")
        format_name = next((name for name, (ext, _) in MIME_TYPES.items() if args.destination.suffix == f".{ext}"), None)
        if format_name is None:
            raise ValueError("Choose an .md, .txt, .docx, .pdf or .epub destination.")
        with args.destination.open("xb") as handle:
            handle.write(render(format_name, novel.title or "Manuscript", chapters, novel.id,
                                language_code((novel.specification_json or {}).get("writing_language"))))
        print(args.destination)
    elif args.command == "token":
        from apps.api.auth import issue_token
        print(issue_token(args.email))


def _show_job(job_id: str) -> None:
    from memory.jobs import get_job
    job = get_job(job_id)
    if job is None:
        raise LookupError("Job not found")
    print(json.dumps({"job_id": job.id, "status": job.status, "detail": job.detail}))
    if job.status == "failed":
        raise SystemExit(1)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1].startswith("--") and sys.argv[1] != "--help":
        _legacy_main()
        return
    parser = _commands()
    args = parser.parse_args()
    try:
        _run_command(args)
    except (ValueError, LookupError, RuntimeError, FileExistsError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()

