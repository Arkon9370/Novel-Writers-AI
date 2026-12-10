"""
mcp_servers/knowledge_server/server.py
-----------------------------------------
Knowledge MCP Server. Exposes retrieval over ingested reference
documents, prior chapter/scene summaries, and Story Bible facts as MCP
tools -- this is the boundary agents call instead of importing
memory.story_bible / memory.vector_store directly.

Run standalone:  python -m mcp_servers.knowledge_server.server
"""
from __future__ import annotations
from mcp.server.mcpserver import MCPServer
import json

from memory.factory import get_story_bible

mcp = MCPServer("knowledge-server")


@mcp.tool()
def search_reference_documents(novel_id: str, query: str, k: int = 5, structured: bool = False) -> str:
    """
    Semantic search over ingested reference documents for this novel.
    Returns formatted chunks with source/page provenance.
    """
    bible = get_story_bible(novel_id)
    hits = bible.retrieve_relevant(query, k=max(1, min(k, 20)), kind="reference_document")
    if structured:
        return json.dumps([{"text": h.text, "metadata": h.metadata, "score": h.score} for h in hits])
    if not hits:
        return "No relevant reference document chunks found."
    return "\n\n---\n\n".join(
        f"[source:{h.metadata.get('source', 'unknown')} "
        f"page:{h.metadata.get('page', 'n/a')} score:{h.score}]\n{h.text}"
        for h in hits
    )


@mcp.tool()
def retrieve_document(novel_id: str, document_id: str) -> str:
    """List all indexed chunks belonging to a given ingested document_id."""
    bible = get_story_bible(novel_id)
    if bible.vector_store is None:
        return "No vector store configured."
    where = {"$and": [{"novel_id": novel_id}, {"doc_id": document_id}]}
    chunks = bible.vector_store.lookup(where, limit=100)
    return json.dumps([{"text": chunk.text, "metadata": chunk.metadata} for chunk in chunks])


@mcp.tool()
def search_story_bible(novel_id: str, query: str, k: int = 5) -> str:
    """Semantic search over chapter/scene summaries stored in the Story Bible."""
    bible = get_story_bible(novel_id)
    hits = bible.retrieve_relevant(query, k=max(1, min(k, 20)), kind="chapter_summary")
    if not hits:
        hits = bible.retrieve_relevant(query, k=max(1, min(k, 20)), kind="scene_summary")
    if not hits:
        return "No relevant Story Bible summaries found."
    return "\n\n".join(f"[chapter {h.metadata.get('chapter')}] {h.text}" for h in hits)


@mcp.tool()
def search_previous_chapters(novel_id: str, query: str, k: int = 3) -> str:
    """Alias of search_story_bible scoped explicitly to chapter summaries."""
    return search_story_bible(novel_id, query, k)


@mcp.tool()
def search_previous_scenes(novel_id: str, query: str, k: int = 3) -> str:
    """Search indexed scene summaries scoped to the novel."""
    hits = get_story_bible(novel_id).retrieve_relevant(query, k=max(1, min(k, 20)), kind="scene_summary")
    return "\n\n".join(f"[scene {h.metadata['chapter']}.{h.metadata['scene']}] {h.text}" for h in hits)


if __name__ == "__main__":
    from mcp_servers.runner import run_from_env
    run_from_env(mcp)
