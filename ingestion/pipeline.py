"""
ingestion/pipeline.py
------------------------
Upload -> file type detection -> extraction -> chunking -> metadata ->
embedding -> vector store (Section 10), preserving page/section
provenance the whole way so ResearchItem.page/source are never guessed.
"""
from __future__ import annotations
import hashlib
from pathlib import Path

from ingestion.loaders import load_file
from ingestion.chunker import chunk_text
from memory.story_bible import StoryBible


def ingest_file(path: str | Path, story_bible: StoryBible, source_label: str | None = None) -> dict:
    path = Path(path)
    if not path.exists():
        return {"status": "error", "error": f"File not found: {path}", "chunks_added": 0}

    try:
        sections = load_file(path)
    except ValueError as exc:
        return {"status": "error", "error": str(exc), "chunks_added": 0}
    except Exception as exc:
        return {"status": "error", "error": f"Failed to read file: {exc}", "chunks_added": 0}

    label = source_label or path.name
    # scope the id by both novel and content: identical reference text
    # ingested for two different novels must not collide and silently
    # dedupe against each other (chunk IDs are globally unique in the
    # shared vector collection, keyed by novel_id + content hash).
    content_hash = hashlib.md5(path.read_bytes()).hexdigest()[:10]
    doc_id = f"{story_bible.novel_id}_{content_hash}"

    total_chunks = 0
    for text, section_meta in sections:
        for i, chunk in enumerate(chunk_text(text)):
            metadata = {"source": label, "filename": path.name, **section_meta, "chunk_in_section": i}
            story_bible.index_reference_chunk(doc_id, total_chunks, chunk, metadata)
            total_chunks += 1

    return {"status": "success", "source": label, "document_id": doc_id, "chunks_added": total_chunks}
