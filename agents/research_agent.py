"""
agents/research_agent.py
-------------------------
M3: retrieves via the Knowledge MCP Server (real MCP stdio call) instead
of importing memory.factory directly -- this is the tool boundary
Section 12 requires. Falls back to a direct in-process call only if the
MCP subprocess genuinely can't start (e.g. constrained environments),
and always logs which path was used rather than failing silently.
"""
from __future__ import annotations
import json
from models.state import NovelState
from models.novel import ResearchItem
from mcp_servers.client import get_client
from utils.logger import warn


def _query_knowledge_server(novel_id: str, query: str, k: int = 5) -> str | None:
    try:
        client = get_client("mcp_servers.knowledge_server.server")
        return client.call_tool("search_reference_documents", {"novel_id": novel_id, "query": query, "k": k})
    except Exception as exc:
        warn(f"Knowledge MCP server unavailable ({exc}); falling back to direct Story Bible call.")
        return None


def _parse_mcp_chunks(raw: str) -> list[ResearchItem]:
    if raw.startswith("No relevant"):
        return []
    items = []
    for block in raw.split("\n\n---\n\n"):
        header, _, text = block.partition("]\n")
        if not text:
            continue
        source = "unknown"
        page = None
        score = 0.5
        for token in header.strip("[]").split():
            if token.startswith("source:"):
                source = token.split(":", 1)[1]
            elif token.startswith("page:"):
                page_val = token.split(":", 1)[1]
                page = int(page_val) if page_val.isdigit() else None
            elif token.startswith("score:"):
                try:
                    score = float(token.split(":", 1)[1])
                except ValueError:
                    pass
        items.append(ResearchItem(claim=text.strip()[:400], source=source, page=page, confidence=score, kind="retrieved"))
    return items


def run_research_agent(state: NovelState) -> NovelState:
    spec = state["novel_specification"]
    outline = state.get("story_outline")
    chapter_num = state.get("current_chapter", 1)
    novel_id = state.get("novel_id", "novel-1")

    research: list[ResearchItem] = []

    if spec.reference_document_ids:
        chapter = next((c for c in outline.chapters if c.number == chapter_num), None) if outline else None
        query = chapter.objective if chapter else spec.title

        raw = _query_knowledge_server(novel_id, query, k=5)
        if raw is None:
            # fallback path: direct in-process call
            from memory.factory import get_story_bible
            hits = get_story_bible(novel_id).retrieve_relevant(query, k=5, kind="reference_document")
            research = [
                ResearchItem(claim=h.text[:400], source=h.metadata.get("source", "unknown"),
                             document_id=h.metadata.get("filename"), page=h.metadata.get("page"),
                             confidence=h.score, kind="retrieved")
                for h in hits
            ]
        else:
            research = _parse_mcp_chunks(raw)

        if not research:
            research.append(ResearchItem(
                claim="Reference documents were provided but no indexed chunks matched this "
                      "chapter's objective closely enough to pass the relevance threshold.",
                source="system", kind="uncertain", confidence=0.0,
            ))

    return {**state, "research_context": research, "workflow_status": "researched"}


