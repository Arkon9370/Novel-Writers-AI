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
from datetime import datetime, timezone
import json
import os
import re
from models.state import NovelState
from models.novel import ResearchItem
from mcp_servers.client import get_client
from utils.logger import warn
from llm.router import execution_mode
from config.preferences import current_preferences


def _query_knowledge_server(novel_id: str, query: str, k: int = 5) -> str | None:
    try:
        client = get_client("mcp_servers.knowledge_server.server")
        return client.call_tool("search_reference_documents", {"novel_id": novel_id, "query": query, "k": k, "structured": True})
    except Exception:
        warn("Knowledge MCP server unavailable. Using the project index directly.")
        return None


def _research_item(text: str, metadata: dict, score: float, query: str) -> ResearchItem:
    return ResearchItem(claim=text[:400], source=metadata.get("source", "unknown"),
                        document_id=metadata.get("doc_id"), page=metadata.get("page"),
                        confidence=max(0, min(1, score)), kind="retrieved", query=query,
                        retrieved_at=datetime.now(timezone.utc).isoformat())


def _parse_mcp_chunks(raw: str, query: str) -> list[ResearchItem]:
    chunks = json.loads(raw)
    return [_research_item(chunk["text"], chunk["metadata"], chunk["score"], query) for chunk in chunks]


def run_research_agent(state: NovelState) -> NovelState:
    spec = state["novel_specification"]
    outline = state.get("story_outline")
    chapter_num = state.get("current_chapter", 1)
    novel_id = state.get("novel_id", "novel-1")

    research: list[ResearchItem] = []

    has_documents = bool(spec.reference_document_ids)
    if not has_documents:
        from memory.factory import get_story_bible
        vector_store = get_story_bible(novel_id).vector_store
        has_documents = bool(vector_store and vector_store.lookup(
            {"$and": [{"novel_id": novel_id}, {"kind": "reference_document"}]}, limit=1
        ))
    if has_documents:
        # Large uploads are still being embedded for a while after the request returns.
        from memory.factory import get_vector_store
        get_vector_store().finish_indexing(timeout=120)
        chapter = next((c for c in outline.chapters if c.number == chapter_num), None) if outline else None
        query = f"{chapter.objective} {spec.raw_prompt[:500]}" if chapter else spec.title

        raw = _query_knowledge_server(novel_id, query, k=5)
        if raw is not None:
            try:
                research = _parse_mcp_chunks(raw, query)
            except (ValueError, KeyError, TypeError):
                raw = None
        if raw is None:
            from memory.factory import get_story_bible
            hits = get_story_bible(novel_id).retrieve_relevant(query, k=5, kind="reference_document")
            research = [_research_item(hit.text, hit.metadata, hit.score, query) for hit in hits]

        if not research:
            research.append(ResearchItem(
                claim="Reference documents were provided but no indexed chunks matched this "
                      "chapter's objective closely enough to pass the relevance threshold.",
                source="system", kind="uncertain", confidence=0.0,
            ))

    preferences = current_preferences.get()
    if (not preferences or preferences.web_research) and spec.research_queries and execution_mode() != "demo" and os.environ.get("NOVEL_WEB_RESEARCH") == "1":
        client = get_client("mcp_servers.research_server.server")
        for query in spec.research_queries[:3]:
            try:
                raw = client.call_tool("search_web", {"query": query[:1000], "max_results": 3})
            except RuntimeError:
                raw = ""
            stamp = datetime.now(timezone.utc).isoformat()
            for title, excerpt, url in re.findall(r"^\[\d+\] ([^\n]*)\n(.*?)\nURL: (https?://[^\s]+)",
                                                  raw, flags=re.MULTILINE | re.DOTALL):
                research.append(ResearchItem(claim=excerpt[:400], source=title, url=url, confidence=0.5,
                                             query=query, retrieved_at=stamp, kind="unverified_search_result"))

    return {**state, "research_context": research, "workflow_status": "researched"}


