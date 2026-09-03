"""
mcp_servers/runner.py
------------------------
Shared entry-point helper: run a server over stdio (default, used by
mcp_servers/client.py for in-process subprocess calls -- this is what's
tested throughout tests/test_mcp_servers.py) or over streamable-HTTP
(used when the server runs as its own container in docker-compose,
reachable over the network by name, e.g. http://mcp-knowledge:8000/mcp).

Controlled by env vars so the exact same server code runs both ways:
    MCP_TRANSPORT=streamable-http MCP_PORT=8000 python -m mcp_servers.knowledge_server.server
"""
from __future__ import annotations
import os


def run_from_env(server) -> None:
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "streamable-http":
        host = os.environ.get("MCP_HOST", "0.0.0.0")
        port = int(os.environ.get("MCP_PORT", "8000"))
        server.run(transport="streamable-http", host=host, port=port)
    else:
        server.run()
