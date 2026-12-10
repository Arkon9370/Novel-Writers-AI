"""
memory/factory.py
--------------------
Builds a VectorStore + StoryBible from config.yaml. Keeps agents from
knowing which vector backend or embedding function is in play.
"""
from __future__ import annotations
from functools import lru_cache
import os

from config.settings import CONFIG
from ingestion.embeddings import get_embedding_function
from memory.vector_store import VectorStore, ChromaVectorStore
from memory.story_bible import StoryBible


@lru_cache(maxsize=None)
def get_vector_store() -> VectorStore:
    cfg = CONFIG.get("vector_store", {})
    kind = cfg.get("kind", "chroma")
    if kind != "chroma":
        raise ValueError(f"Unsupported vector store kind '{kind}' (only 'chroma' implemented in M2)")

    embed_fn = get_embedding_function(cfg.get("embedding", {}))
    return ChromaVectorStore(
        persist_directory=cfg.get("persist_directory", "./vector_store"),
        collection_name=cfg.get("collection_name", "novel_writer"),
        embedding_function=embed_fn,
        relevance_threshold=cfg.get("relevance_threshold", 0.0),
    )


@lru_cache(maxsize=256)
def get_story_bible(novel_id: str) -> StoryBible:
    cfg = CONFIG.get("story_bible", {})
    sql_novel_id = None
    if os.environ.get("NOVEL_BIBLE_STORE") == "sql":
        from memory.sql_store import get_novel_by_thread
        novel = get_novel_by_thread(novel_id)
        sql_novel_id = novel.id if novel else None
    return StoryBible(
        novel_id=novel_id,
        storage_dir=cfg.get("storage_dir", "./story_bible"),
        vector_store=get_vector_store(),
        sql_novel_id=sql_novel_id,
    )
