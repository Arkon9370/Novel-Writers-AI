"""
memory/story_bible.py
------------------------
Persistent Story Bible (Section 13). M2 gives it two backends:

  1. Structured storage -- a JSON file per novel (Postgres in M5).
     Holds characters, locations, world rules, plot threads,
     timeline events -- exact-lookup data the Writer/critics need
     verbatim, not similarity-matched.

  2. Semantic storage -- a VectorStore collection of chapter/scene
     summaries and ingested reference-document chunks, for
     "what's relevant to this scene" retrieval (Section 43, Level 3/4).

The Writer should never need the whole novel in context: it asks the
Story Bible for exact character/location facts, and asks the vector
index for the top-k relevant summaries/reference chunks.
"""
from __future__ import annotations
import json
import time
from pathlib import Path
from typing import Any

from memory.vector_store import VectorStore, RetrievedChunk
from models.novel import Character


class StoryBible:
    def __init__(self, novel_id: str, storage_dir: str, vector_store: VectorStore | None = None):
        self.novel_id = novel_id
        self.path = Path(storage_dir) / f"{novel_id}_bible.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.vector_store = vector_store
        self._data: dict[str, Any] = self._load()

    # ---------------------------------------------------------------- IO
    def _load(self) -> dict:
        if self.path.exists():
            return json.loads(self.path.read_text())
        return {
            "characters": {}, "locations": {}, "world_rules": {},
            "factions": {}, "timeline": [], "plot_threads": [],
            "foreshadowing": [], "created_at": time.time(),
        }

    def _save(self) -> None:
        self.path.write_text(json.dumps(self._data, indent=2, default=str))

    # ------------------------------------------------------- structured
    def upsert_character(self, character: Character) -> None:
        self._data["characters"][character.name] = character.model_dump()
        self._save()

    def get_character(self, name: str) -> Character | None:
        raw = self._data["characters"].get(name)
        return Character.model_validate(raw) if raw else None

    def list_characters(self) -> list[Character]:
        return [Character.model_validate(v) for v in self._data["characters"].values()]

    def add_world_rule(self, key: str, rule: str) -> None:
        self._data["world_rules"][key] = rule
        self._save()

    def get_world_rules(self) -> dict[str, str]:
        return dict(self._data["world_rules"])

    def add_timeline_event(self, chapter: int, description: str) -> None:
        self._data["timeline"].append({"chapter": chapter, "description": description, "ts": time.time()})
        self._save()

    def get_timeline(self) -> list[dict]:
        return list(self._data["timeline"])

    def add_plot_thread(self, thread: str, status: str = "open") -> None:
        self._data["plot_threads"].append({"thread": thread, "status": status})
        self._save()

    def get_open_plot_threads(self) -> list[str]:
        return [t["thread"] for t in self._data["plot_threads"] if t["status"] == "open"]

    def resolve_plot_thread(self, thread: str) -> None:
        for t in self._data["plot_threads"]:
            if t["thread"] == thread:
                t["status"] = "resolved"
        self._save()

    # ------------------------------------------------------------ vector
    def index_chapter_summary(self, chapter: int, summary: str, metadata: dict | None = None) -> None:
        if self.vector_store is None:
            return
        meta = {"novel_id": self.novel_id, "chapter": chapter, "kind": "chapter_summary", **(metadata or {})}
        self.vector_store.add_documents([summary], [meta], [f"{self.novel_id}_ch{chapter}_summary"])

    def index_reference_chunk(self, doc_id: str, chunk_index: int, text: str, metadata: dict | None = None) -> None:
        if self.vector_store is None:
            return
        meta = {"novel_id": self.novel_id, "doc_id": doc_id, "chunk_index": chunk_index,
                "kind": "reference_document", **(metadata or {})}
        self.vector_store.add_documents([text], [meta], [f"{doc_id}_chunk_{chunk_index}"])

    def retrieve_relevant(self, query: str, k: int = 5, kind: str | None = None) -> list[RetrievedChunk]:
        if self.vector_store is None:
            return []
        # Always scope to this novel: the underlying collection is shared
        # across novels (one Chroma collection, many tenants distinguished
        # by metadata), so an unscoped query can surface another novel's
        # chunks once the collection has enough volume. novel_id is always
        # a filter, kind is an additional filter when given.
        filters = [{"novel_id": self.novel_id}]
        if kind:
            filters.append({"kind": kind})
        where = filters[0] if len(filters) == 1 else {"$and": filters}
        return self.vector_store.similarity_search(query, k=k, where=where)
