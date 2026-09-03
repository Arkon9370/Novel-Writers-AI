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

from memory.factory import get_story_bible

mcp = MCPServer("knowledge-server")


@mcp.tool()
def search_reference_documents(novel_id: str, query: str, k: int = 5) -> str:
    """
    Semantic search over ingested reference documents for this novel.
    Returns formatted chunks with source/page provenance.
    """
    bible = get_story_bible(novel_id)
    hits = bible.retrieve_relevant(query, k=k, kind="reference_document")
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
    # naive scan via similarity search seeded with the doc_id isn't reliable;
    # this is a placeholder until the VectorStore ABC grows a metadata filter
    # (M2 note kept honest: exact-id listing needs a `get_by_metadata` method).
    return (
        "retrieve_document requires a metadata-filtered fetch not yet in the "
        "VectorStore ABC (see memory/vector_store.py TODO for M3.5). Use "
        "search_reference_documents with a query instead."
    )


@mcp.tool()
def search_story_bible(novel_id: str, query: str, k: int = 5) -> str:
    """Semantic search over chapter/scene summaries stored in the Story Bible."""
    bible = get_story_bible(novel_id)
    hits = bible.retrieve_relevant(query, k=k, kind="chapter_summary")
    if not hits:
        return "No relevant Story Bible summaries found."
    return "\n\n".join(f"[chapter {h.metadata.get('chapter')}] {h.text}" for h in hits)


@mcp.tool()
def search_previous_chapters(novel_id: str, query: str, k: int = 3) -> str:
    """Alias of search_story_bible scoped explicitly to chapter summaries."""
    return search_story_bible(novel_id, query, k)


@mcp.tool()
def search_previous_scenes(novel_id: str, query: str, k: int = 3) -> str:
    """
    Semantic search over indexed scene-level content. In M3, scenes are
    indexed at chapter granularity (see story_bible.index_chapter_summary);
    finer scene-level indexing is a straightforward extension.
    """
    return search_story_bible(novel_id, query, k)


if __name__ == "__main__":
    from mcp_servers.runner import run_from_env
    run_from_env(mcp)
