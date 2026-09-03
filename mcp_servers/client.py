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
import sys
import threading
from concurrent.futures import Future
from contextlib import AsyncExitStack
from functools import lru_cache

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
        self._stack: AsyncExitStack | None = None
        self._ready = threading.Event()
        self._start_error: Exception | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=30)
        if self._start_error:
            raise self._start_error

    def _run_loop(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._connect())
            self._ready.set()
            self._loop.run_forever()
        except Exception as exc:  # pragma: no cover - startup failure path
            self._start_error = exc
            self._ready.set()

    async def _connect(self) -> None:
        self._stack = AsyncExitStack()
        if self.server_module:
            params = StdioServerParameters(command=sys.executable, args=["-m", self.server_module])
            read, write = await self._stack.enter_async_context(stdio_client(params))
        else:
            read, write = await self._stack.enter_async_context(streamable_http_client(self.http_url))
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        await self._session.initialize()

    def call_tool(self, tool_name: str, arguments: dict) -> str:
        if self._thread is None:
            self.start()
        fut: Future = asyncio.run_coroutine_threadsafe(
            self._call_tool_async(tool_name, arguments), self._loop
        )
        result = fut.result(timeout=60)
        return result

    async def _call_tool_async(self, tool_name: str, arguments: dict) -> str:
        result = await self._session.call_tool(tool_name, arguments)
        parts = []
        for block in result.content:
            text = getattr(block, "text", None)
            if text is not None:
                parts.append(text)
        return "\n".join(parts)

    def list_tools(self) -> list[str]:
        if self._thread is None:
            self.start()
        fut: Future = asyncio.run_coroutine_threadsafe(self._list_tools_async(), self._loop)
        return fut.result(timeout=30)

    async def _list_tools_async(self) -> list[str]:
        result = await self._session.list_tools()
        return [t.name for t in result.tools]

    def close(self) -> None:
        if self._loop is not None and self._thread is not None:
            async def _shutdown():
                if self._stack:
                    await self._stack.aclose()
            fut = asyncio.run_coroutine_threadsafe(_shutdown(), self._loop)
            try:
                fut.result(timeout=10)
            except Exception:
                pass
            self._loop.call_soon_threadsafe(self._loop.stop)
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
    import os
    env_key = "MCP_" + server_module.split(".")[-2].upper() + "_URL"
    http_url = os.environ.get(env_key)
    cache_key = http_url or server_module
    if http_url:
        return _get_client_cached(cache_key, None, http_url)
    return _get_client_cached(cache_key, server_module, None)


@atexit.register
def _close_all_clients() -> None:
    for client in _clients.values():
        client.close()
