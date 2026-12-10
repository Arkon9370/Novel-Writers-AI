"""
ingestion/pipeline.py
------------------------
Upload -> file type detection -> extraction -> chunking -> metadata ->
embedding -> vector store (Section 10), preserving page/section
provenance the whole way so ResearchItem.page/source are never guessed.
"""
from __future__ import annotations
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from config.settings import CONFIG
from config.preferences import current_preferences
from ingestion.loaders import load_file
from ingestion.chunker import chunk_text
from memory.story_bible import StoryBible


def ingest_file(path: str | Path, story_bible: StoryBible, source_label: str | None = None, replace: bool = False) -> dict:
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
    content_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    doc_id = f"{story_bible.novel_id}_{content_hash}"

    if not any(text.strip() for text, _ in sections):
        message = "No extractable text found. Scanned PDFs require OCR." if path.suffix.lower() == ".pdf" else "No extractable text found."
        return {"status": "error", "error": message, "chunks_added": 0}

    if replace and story_bible.vector_store:
        story_bible.vector_store.delete_matching({"$and": [{"novel_id": story_bible.novel_id}, {"doc_id": doc_id}]})
    indexed = 0
    batch = []
    rules = dict(CONFIG.get("ingestion", {}))
    preferences = current_preferences.get()
    if preferences:
        for key in ("chunk_size", "chunk_overlap"):
            if (value := getattr(preferences, key)) is not None:
                rules["overlap" if key == "chunk_overlap" else key] = value
    timestamp = datetime.now(timezone.utc).isoformat()
    for text, section_meta in sections:
        for i, chunk in enumerate(chunk_text(text, chunk_size=rules.get("chunk_size", 800),
                                             overlap=rules.get("overlap", 100))):
            metadata = {"source": label, "filename": label, "content_hash": content_hash,
                        "created_at": timestamp, **section_meta, "chunk_in_section": i}
            batch.append((chunk, metadata))
            if len(batch) >= 64:
                story_bible.index_reference_chunks(doc_id, batch, indexed)
                indexed += len(batch)
                batch = []
    if batch:
        story_bible.index_reference_chunks(doc_id, batch, indexed)
        indexed += len(batch)

    return {"status": "success", "source": label, "document_id": doc_id,
            "chunks_added": indexed, "content_hash": content_hash}
