"""Launch the packaged workspace and serve its static browser build."""
from argparse import ArgumentParser
from contextlib import contextmanager, ExitStack, nullcontext, redirect_stderr, redirect_stdout
import errno
import logging
import multiprocessing
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
import tomllib
import webbrowser

from utils.resources import resource_path


HOST = "127.0.0.1"
NAME = "novel-writers-ai"


def version() -> str:
    if getattr(sys, "frozen", False):
        return resource_path("release-version.txt").read_text(encoding="utf-8").strip()
    return tomllib.loads(resource_path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def user_directory() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    else:
        base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / NAME


def configure_workspace(directory: Path, *, selftest: bool) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    os.environ["NOVEL_DATA_DIR"] = str(directory.resolve())
    os.environ["NOVEL_WORKER_MODE"] = "embedded"
    os.environ.setdefault("XDG_CACHE_HOME", str(directory / "cache"))
    os.environ.setdefault("NOVEL_MODEL_CACHE", str(directory / "models"))
    config = directory / "config.yaml"
    font = resource_path("fonts", "DejaVuSans.ttf")
    if config.is_file():
        os.environ.setdefault("NOVEL_CONFIG", str(config))
    if font.is_file():
        os.environ.setdefault("NOVEL_PDF_FONT", str(font))
    if selftest:
        for key in ("NOVEL_CONFIG", "NOVEL_AUTH_SECRET", "NOVEL_BIBLE_STORE", "DATABASE_URL", "REDIS_URL",
                    "MCP_KNOWLEDGE_SERVER_URL", "MCP_STORY_SERVER_URL", "MCP_RESEARCH_SERVER_URL", "MCP_UTILITY_SERVER_URL"):
            os.environ.pop(key, None)
        os.environ.update(NOVEL_LLM_MODE="demo", NOVEL_EMBEDDING="hashing", NOVEL_WEB_RESEARCH="0", NOVEL_MAX_MODEL_REQUESTS="400",
                          NOVEL_MAX_MODEL_TOKENS="0", ANONYMIZED_TELEMETRY="FALSE")
        if font.is_file():
            os.environ["NOVEL_PDF_FONT"] = str(font)
        os.environ.pop("MCP_TRANSPORT", None)


def run_mcp_server(module: str) -> None:
    from mcp_servers.runner import run_from_env
    from mcp_servers.knowledge_server.server import mcp as knowledge
    from mcp_servers.research_server.server import mcp as research
    from mcp_servers.story_server.server import mcp as story
    from mcp_servers.utility_server.server import mcp as utility

    servers = {"knowledge": knowledge, "research": research, "story": story, "utility": utility}
    allowed = {f"mcp_servers.{name}_server.server": server for name, server in servers.items()}
    if module not in allowed:
        raise SystemExit("Unknown bundled MCP server.")
    if sys.stdin is None or sys.stdout is None:
        # A windowed bootloader leaves the Python streams unset even when MCP provides pipes.
        import ctypes
        from ctypes import wintypes
        import msvcrt

        get_handle = ctypes.WinDLL("kernel32", use_last_error=True).GetStdHandle
        get_handle.argtypes = [wintypes.DWORD]
        get_handle.restype = wintypes.HANDLE
        for name, number, mode in (("stdin", -10, "r"), ("stdout", -11, "w"), ("stderr", -12, "w")):
            if getattr(sys, name) is not None:
                continue
            handle = get_handle(number)
            if handle in (None, ctypes.c_void_p(-1).value):
                raise SystemExit("Bundled MCP server must be launched with stdio pipes.")
            fd = msvcrt.open_osfhandle(handle, os.O_BINARY | (os.O_RDONLY if mode == "r" else os.O_WRONLY))
            setattr(sys, name, open(fd, mode, encoding="utf-8", buffering=1))
    run_from_env(allowed[module])


@contextmanager
def listen(port: int):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if os.name == "nt":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((HOST, port))
        except OSError as exc:
            if exc.errno not in {errno.EADDRINUSE, 10048} and getattr(exc, "winerror", None) not in {10048, 10013}:
                raise
            listener.bind((HOST, 0))
        yield listener


def wait_for(action, timeout: float):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        if result := action():
            return result
        sleep(0.1)
    raise TimeoutError("Timed out waiting for the workspace.")


def wait_until_ready(client) -> None:
    import httpx

    def ready():
        try:
            return client.get("/health").raise_for_status().json()["status"] == "ok"
        except httpx.TransportError:
            return False

    wait_for(ready, 30)


def open_browser(url: str) -> None:
    import httpx

    try:
        with httpx.Client(base_url=url, trust_env=False, timeout=2) as client:
            wait_until_ready(client)
        if sys.platform.startswith("linux") and (opener := shutil.which("xdg-open")):
            env = os.environ.copy()
            env.pop("LD_LIBRARY_PATH", None)
            if original := env.pop("LD_LIBRARY_PATH_ORIG", None):
                env["LD_LIBRARY_PATH"] = original
            subprocess.Popen([opener, url], env=env)
        elif not webbrowser.open(url):
            logging.warning("Open %s in your browser.", url)
    except (OSError, TimeoutError, httpx.HTTPError):
        logging.warning("Open %s in your browser when the workspace is ready.", url)


def self_test(server, listener, url: str) -> None:
    import httpx
    from mcp_servers.client import get_client
    from memory import sql_store
    from memory.factory import get_story_bible, get_vector_store

    thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    mcp = get_client("mcp_servers.knowledge_server.server")
    thread.start()
    try:
        with httpx.Client(base_url=url, timeout=5, trust_env=False) as client:
            wait_until_ready(client)
            page = client.get("/").raise_for_status().text
            asset = re.search(r'<script[^>]+src="(/_next/[^\"]+\.js)"', page)
            if not asset or not client.get(asset.group(1)).raise_for_status().content:
                raise RuntimeError("The static workspace did not serve its JavaScript.")
            if client.get("/api/settings").raise_for_status().json()["mode"] != "demo":
                raise RuntimeError("Self-test requires deterministic demo mode.")
            if "search_reference_documents" not in mcp.list_tools():
                raise RuntimeError("The bundled MCP subprocess did not expose its tools.")
            project = client.post("/api/projects", json={"project_name": "Release smoke test"}).raise_for_status().json()
            run = client.post("/api/novels", json={
                "project_id": project["project_id"], "prompt": "An archivist returns a missing ledger.",
                "chapter_count": 1, "scenes_per_chapter": 1,
            }).raise_for_status().json()
            novel = f"/api/novels/{run['novel_id']}"

            def completed():
                job = client.get(f"/api/jobs/{run['job_id']}").raise_for_status().json()
                if job["status"] == "failed":
                    raise RuntimeError(job["detail"].get("error", "Demo generation failed."))
                return job["status"] == "completed"

            wait_for(completed, 90)
            chapter = client.get(f"{novel}/chapters").raise_for_status().json()["chapters"][0]
            if not chapter["scenes"][0]["prose"]:
                raise RuntimeError("The demo did not generate scene prose.")
            if not client.get(f"{novel}/export/pdf").raise_for_status().content.startswith(b"%PDF-"):
                raise RuntimeError("PDF export failed.")
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        mcp.close()
        # Release native file handles before removing the temporary Windows workspace.
        get_story_bible.cache_clear()
        if get_vector_store.cache_info().currsize:
            get_vector_store().close()
            get_vector_store.cache_clear()
        if sql_store.get_engine.cache_info().currsize:
            sql_store.get_engine().dispose()
    if thread.is_alive():
        raise RuntimeError("The self-test server did not shut down.")


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--mcp-server":
        run_mcp_server(sys.argv[2])
        return 0

    parser = ArgumentParser(prog=NAME)
    parser.add_argument("--version", action="version", version=version())
    parser.add_argument("--port", type=int, default=os.environ.get("NOVEL_PORT", "8000"), help="Loopback port, or 0 for a free port")
    parser.add_argument("--no-browser", action="store_true", help="Print the URL without opening a browser")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--selftest", action="store_true", help="Run the offline demo against a temporary workspace")
    args = parser.parse_args()
    if args.device == "cuda":
        parser.error("This launcher has no CUDA inference engine. Configure a GPU-enabled Ollama service in Settings.")
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535.")

    workspace = TemporaryDirectory(prefix="novel-selftest-") if args.selftest else nullcontext(user_directory())
    with workspace as directory, ExitStack() as streams:
        configure_workspace(Path(directory), selftest=args.selftest)
        if sys.stderr is None:
            # PyInstaller's optional Windows GUI subsystem build has no console.
            log = streams.enter_context((Path(directory) / "novel-writers.log").open("a", encoding="utf-8", buffering=1))
            streams.enter_context(redirect_stderr(log))
            streams.enter_context(redirect_stdout(log))
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("fontTools").setLevel(logging.WARNING)
        logging.info("Workspace device: CPU. Configured live providers manage their own inference devices.")
        import uvicorn
        from fastapi.staticfiles import StaticFiles
        from apps.api.main import app, routes

        app.include_router(routes, prefix="/api", include_in_schema=False)
        app.mount("/", StaticFiles(directory=resource_path("apps", "frontend", "out"), html=True), name="workspace")
        config = uvicorn.Config(app, host=HOST, loop="asyncio", http="h11", ws="none", use_colors=False, access_log=False)
        server = uvicorn.Server(config)
        with listen(0 if args.selftest else args.port) as listener:
            url = f"http://{HOST}:{listener.getsockname()[1]}"
            logging.info("Workspace URL %s", url)
            if args.selftest:
                try:
                    self_test(server, listener, url)
                except Exception as exc:
                    logging.error("Self-test failed: %s", exc)
                    return 1
                logging.info("Self-test passed: health, static assets, MCP, demo generation, and PDF export.")
            else:
                if not args.no_browser:
                    Thread(target=open_browser, args=(url,), daemon=True).start()
                server.run(sockets=[listener])
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
