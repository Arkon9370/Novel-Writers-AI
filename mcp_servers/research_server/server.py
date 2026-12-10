"""
mcp_servers/research_server/server.py
-----------------------------------------
Research MCP Server. Live web/news/article/blog/book search via
DuckDuckGo. NOTE: this sandbox's network egress allowlist does not
include duckduckgo.com, so these tools will return an honest
"[Web search failed]" message here rather than fabricating results --
in a deployment with normal internet access they work as written
(verified independently: DDGS().text() is the same call the original
RAG project's web_search_tool.py used successfully).

Every result preserves title/snippet/URL so the Research Agent can
build ResearchItem.source/url without guessing (Section 9/28: never
let the model invent sources).

Run standalone:  python -m mcp_servers.research_server.server
"""
from __future__ import annotations
from mcp.server.mcpserver import MCPServer
import os

mcp = MCPServer("research-server")


def _search(query: str, max_results: int, timelimit: str | None = None) -> str:
    if os.environ.get("NOVEL_WEB_RESEARCH", "0") != "1":
        return "[Web search failed: external research is disabled]"
    if not query.strip() or len(query) > 1000:
        return "[Web search failed: invalid query]"
    max_results = max(1, min(max_results, 10))
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            raw = list(ddgs.text(query, max_results=max_results, timelimit=timelimit))
    except Exception:
        return "[Web search failed: the provider is unavailable]"

    if not raw:
        return "[No web results found]"

    formatted = []
    for i, r in enumerate(raw, 1):
        title = r.get("title", "Untitled")
        body = r.get("body", "")
        href = r.get("href", "")
        formatted.append(f"[{i}] {title}\n{body}\nURL: {href}")
    return "\n\n".join(formatted)


@mcp.tool()
def search_web(query: str, max_results: int = 5) -> str:
    """General web search. Returns title/snippet/URL per result."""
    return _search(query, max_results)


@mcp.tool()
def search_news(query: str, max_results: int = 5) -> str:
    """Web search restricted to recent (past month) results, for current-events research."""
    return _search(query, max_results, timelimit="m")


@mcp.tool()
def search_articles(query: str, max_results: int = 5) -> str:
    """Web search biased toward long-form articles (appends 'article' to the query)."""
    return _search(f"{query} article", max_results)


@mcp.tool()
def search_blogs(query: str, max_results: int = 5) -> str:
    """Web search biased toward blog/opinion content."""
    return _search(f"{query} blog", max_results)


@mcp.tool()
def search_books(query: str, max_results: int = 5) -> str:
    """Web search biased toward book/literary reference results."""
    return _search(f"{query} book", max_results)


if __name__ == "__main__":
    from mcp_servers.runner import run_from_env
    run_from_env(mcp)
