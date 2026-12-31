"""
mcp_servers/client.py
------------------------
Generic MCP client used by agents to call any of the four servers over
the real MCP protocol -- not a direct Python import. Two transports:

- stdio (default): spawns the server as a subprocess with a persistent
  background event-loop thread. This is what's used in-process (the CLI,
  the FastAPI app) and by every test in tests/test_mcp_servers.py.
- streamable-http: connects to a server already running elsewhere (its
  own container in docker-compose, e.g. http://mcp-knowledge:8000/mcp)
  over the network. Selected by passing a `http_url` instead of a
  `server_module`, or via the MCP_KNOWLEDGE_URL-style env vars that
  apps/api/service.py and the agents check before falling back to stdio.

LangGraph agent nodes are synchronous, so both transports are wrapped in
a persistent background event-loop thread and exposed as a plain
blocking `call_tool()`.
"""
from __future__ import annotations
import asyncio
import atexit
import os
import sys
import threading
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import AsyncExitStack
from functools import lru_cache

from utils.logger import warn
from utils.metrics import execution_counters

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client


class MCPClient:
    """Wraps a single MCP server connection (stdio subprocess or HTTP) with a persistent session."""

    def __init__(self, server_module: str | None = None, http_url: str | None = None):
        """
        Exactly one of server_module ('mcp_servers.research_server.server',
        spawned via stdio) or http_url ('http://mcp-research:8000/mcp',
        connected over the network) must be given.
        """
        if bool(server_module) == bool(http_url):
            raise ValueError("Provide exactly one of server_module or http_url")
        self.server_module = server_module
        self.http_url = http_url
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._session: ClientSession | None = None
        self._shutdown: asyncio.Event | None = None
        self._startup_lock = threading.Lock()
        self._ready = threading.Event()
        self._start_error: Exception | None = None

    def start(self) -> None:
        with self._startup_lock:
            if self._thread is None or not self._thread.is_alive():
                self._ready.clear()
                self._start_error = None
                self._thread = threading.Thread(target=self._run_loop, daemon=True)
                self._thread.start()
            if not self._ready.wait(timeout=25):
                raise TimeoutError("MCP server initialization timed out.")
            if self._start_error:
                raise RuntimeError("MCP server initialization failed.") from self._start_error

    def _run_loop(self) -> None:
        try:
            asyncio.run(self._connect())
        except Exception as exc:
            self._start_error = exc
            self._ready.set()

    async def _connect(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._shutdown = asyncio.Event()
        async with AsyncExitStack() as stack:
            if self.server_module:
                keys = ("NOVEL_CONFIG", "NOVEL_DATA_DIR", "NOVEL_WEB_RESEARCH", "PYTHONPATH",
                        "NOVEL_EMBEDDING", "NOVEL_MODEL_CACHE")
                if self.server_module.split(".")[-2] in {"story_server", "knowledge_server"}:
                    keys += ("DATABASE_URL", "NOVEL_BIBLE_STORE")
                environment = {key: os.environ[key] for key in keys if key in os.environ}
                flag = "--mcp-server" if getattr(sys, "frozen", False) else "-m"
                params = StdioServerParameters(command=sys.executable, args=[flag, self.server_module], env=environment)
                transport = stdio_client(params)
            else:
                transport = streamable_http_client(self.http_url)
            async with asyncio.timeout(20):
                read, write = await stack.enter_async_context(transport)
                self._session = await stack.enter_async_context(ClientSession(read, write))
                await self._session.initialize()
            self._ready.set()
            await self._shutdown.wait()

    def _submit(self, operation, timeout: int):
        self.start()
        future: Future = asyncio.run_coroutine_threadsafe(operation(), self._loop)
        try:
            return future.result(timeout=timeout)
        except TimeoutError:
            future.cancel()
            raise TimeoutError("MCP tool operation timed out.") from None

    def call_tool(self, tool_name: str, arguments: dict) -> str:
        counters = execution_counters.get()
        if counters:
            counters.tool_calls_attempted += 1
        result = self._submit(lambda: self._call_tool_async(tool_name, arguments), 60)
        if counters and not result.startswith("[Web search failed"):
            counters.tool_calls_succeeded += 1
        return result

    async def _call_tool_async(self, tool_name: str, arguments: dict) -> str:
        result = await self._session.call_tool(tool_name, arguments)
        if result.is_error:
            raise RuntimeError(f"MCP tool {tool_name} failed.")
        parts = []
        for block in result.content:
            text = getattr(block, "text", None)
            if text is not None:
                parts.append(text)
        return "\n".join(parts)

    def list_tools(self) -> list[str]:
        return self._submit(self._list_tools_async, 30)

    async def _list_tools_async(self) -> list[str]:
        result = await self._session.list_tools()
        return [t.name for t in result.tools]

    def close(self) -> None:
        with self._startup_lock:
            if self._thread and self._thread.is_alive() and self._loop and self._shutdown:
                try:
                    self._loop.call_soon_threadsafe(self._shutdown.set)
                except RuntimeError:
                    pass
                self._thread.join(timeout=5)
            self._thread = None


_clients: dict[str, MCPClient] = {}


@lru_cache(maxsize=None)
def _get_client_cached(key: str, server_module: str | None, http_url: str | None) -> MCPClient:
    client = MCPClient(server_module=server_module, http_url=http_url)
    _clients[key] = client
    return client


def get_client(server_module: str) -> MCPClient:
    """
    Resolve a client for the given server module. If an env var
    MCP_<SERVER_NAME>_URL is set (e.g. MCP_KNOWLEDGE_SERVER_URL=
    http://mcp-knowledge:8000/mcp for the docker-compose deployment),
    connect over HTTP to that already-running server instead of
    spawning a local stdio subprocess. This lets the exact same agent
    code run against an in-process subprocess (tests, single-container
    deployments) or a horizontally-separated MCP server (multi-container
    docker-compose) with zero code changes -- only an env var differs.
    """
    env_key = "MCP_" + server_module.split(".")[-2].upper() + "_URL"
    http_url = os.environ.get(env_key)
    cache_key = http_url or server_module
    if http_url:
        return _get_client_cached(cache_key, None, http_url)
    return _get_client_cached(cache_key, server_module, None)


def call_or_local(server: str, tool: str, arguments: dict, local: Callable[[], str]) -> str:
    """Call a workflow tool over MCP. Use the in-process equivalent if the server cannot answer."""
    try:
        return get_client(f"mcp_servers.{server}_server.server").call_tool(tool, arguments)
    except Exception as exc:
        warn(f"{server.title()} MCP server unavailable ({type(exc).__name__}). Using the in-process tool.")
        return local()


@atexit.register
def _close_all_clients() -> None:
    for client in _clients.values():
        client.close()
