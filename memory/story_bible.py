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
import fcntl
import json
import os
import re
from contextlib import contextmanager
import time
from pathlib import Path
from typing import Any

from memory.vector_store import VectorStore, RetrievedChunk
from models.novel import Character, Finding, SceneOutput, WorldProfile


class StoryBible:
    def __init__(self, novel_id: str, storage_dir: str, vector_store: VectorStore | None = None,
                 sql_novel_id: str | None = None):
        if not re.fullmatch(r"[\w-]{1,128}", novel_id):
            raise ValueError("Invalid novel identifier")
        self.novel_id = novel_id
        self.path = Path(storage_dir) / f"{novel_id}_bible.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.vector_store = vector_store
        self.sql_novel_id = sql_novel_id


    # ---------------------------------------------------------------- IO
    def _load(self) -> dict:
        if self.sql_novel_id:
            from memory.sql_models import StoryBibleRow
            from memory.sql_store import session_scope
            with session_scope() as session:
                if row := session.get(StoryBibleRow, self.sql_novel_id):
                    return row.data
        return self._load_file()

    def _load_file(self) -> dict:
        if self.path.exists():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return {
            "characters": {}, "locations": {}, "world_rules": {},
            "factions": {}, "timeline": [], "plot_threads": [],
            "foreshadowing": [], "created_at": time.time(),
        }

    @contextmanager
    def _change(self):
        with self.path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.sql_novel_id:
                from memory.sql_models import StoryBibleRow
                from memory.sql_store import session_scope
                with session_scope() as session:
                    row = session.get(StoryBibleRow, self.sql_novel_id, with_for_update=True)
                    data = row.data if row else self._load_file()
                    yield data
                    if row:
                        row.data = dict(data)
                        from sqlalchemy.orm.attributes import flag_modified
                        flag_modified(row, "data")
                    else:
                        session.add(StoryBibleRow(novel_id=self.sql_novel_id, data=data))
                return
            data = self._load_file()
            yield data
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(temporary, self.path)

    @staticmethod
    def _position(key: str) -> tuple[int, int]:
        chapter, scene = key.split(".")
        return int(chapter), int(scene)

    def snapshot(self, *, before: tuple[int, int] | None = None) -> dict[str, Any]:
        data = self._load()
        data["character_profiles"] = {name: dict(profile) for name, profile in data["characters"].items()}
        scenes = data.get("scenes", {})
        if before:
            data["timeline"] = [item for item in data["timeline"]
                                if (item["chapter"], item.get("scene", 1)) < before]
        continuity = {}
        for key, scene in sorted(scenes.items(), key=lambda item: self._position(item[0])):
            chapter, number = self._position(key)
            if before and (chapter, number) >= before:
                break
            status = scene.get("continuity", "current")
            continuity[key] = {"status": status, "version": scene.get("version"), "findings": scene.get("findings", [])}
            if status != "current":
                continue
            data["timeline"].extend(
                {"chapter": chapter, "scene": number, "description": event, "source_version": scene.get("version")}
                for event in scene["events"]
            )
            for name, state in scene.get("character_updates", {}).items():
                if name in data["characters"]:
                    data["characters"][name]["current_state"] = state
            existing = {thread["thread"] for thread in data["plot_threads"]}
            data["plot_threads"].extend(
                {"thread": thread, "status": "open", "source_scene": key}
                for thread in dict.fromkeys(scene["threads"]) if thread not in existing
            )
        data["continuity"] = continuity
        return data

    def world(self, snapshot: dict | None = None) -> WorldProfile:
        data = self._load() if snapshot is None else snapshot
        return WorldProfile(locations=data["locations"], factions=data["factions"],
                            rules=data["world_rules"], history=data.get("world_history", []))

    def _invalidate(self, data: dict, after: tuple[int, int] | None = None) -> None:
        ids = []
        for key, scene in data.get("scenes", {}).items():
            if after is None or self._position(key) > after:
                scene["continuity"] = "needs_review"
                scene["findings"] = []
                ids.append(f"{self.novel_id}_scene_{key}")
        if self.vector_store is not None:
            self.vector_store.delete(ids)

    def edit_world(self, world: WorldProfile) -> None:
        with self._change() as data:
            if self.world(data) == world:
                return
            data.update(locations=world.locations, factions=world.factions,
                        world_rules=world.rules, world_history=world.history)
            self._invalidate(data)

    def edit_character(self, character_id: str, character: Character) -> None:
        with self._change() as data:
            characters = data["characters"]
            old_name = next((name for name, item in characters.items() if item.get("id") == character_id), None)
            if old_name is None:
                raise LookupError("Character not found.")
            if character.name != old_name and character.name in characters:
                raise ValueError("A character with this name already exists.")
            values = character.model_dump(mode="json")
            if characters[old_name] == values:
                return
            del characters[old_name]
            characters[character.name] = values
            if old_name != character.name:
                for profile in characters.values():
                    relationships = profile.get("relationships", {})
                    if old_name in relationships:
                        relationships[character.name] = relationships.pop(old_name)
            self._invalidate(data)

    def upsert_character(self, character: Character) -> None:
        with self._change() as data:
            data["characters"][character.name] = character.model_dump(mode="json")

    def get_character(self, name: str) -> Character | None:
        raw = self.snapshot()["characters"].get(name)
        return Character.model_validate(raw) if raw else None

    def list_characters(self) -> list[Character]:
        return [Character.model_validate(v) for v in self.snapshot()["characters"].values()]

    def save_world(self, world: WorldProfile) -> None:
        with self._change() as data:
            data["world_rules"].update(world.rules)
            data["locations"].update(world.locations)
            data["factions"].update(world.factions)
            data["world_history"] = world.history

    def record_scene(self, draft: SceneOutput, *, version: int | None = None, invalidate_later: bool = False,
                     needs_review: bool = False, findings: list[Finding] | None = None) -> None:
        key = f"{draft.chapter}.{draft.scene}"
        summary = " ".join(draft.new_events) or draft.prose[:300]
        status = "conflict" if findings else "needs_review" if needs_review else "current"
        with self._change() as data:
            scenes = data.setdefault("scenes", {})
            previous = scenes.get(key, {})
            if invalidate_later and (version is None or previous.get("version") != version):
                self._invalidate(data, after=(draft.chapter, draft.scene))
            scenes[key] = {
                "events": draft.new_events, "threads": draft.unresolved_threads, "summary": summary,
                "character_updates": draft.character_updates,
                "status": "draft" if invalidate_later and previous.get("version") != version
                else previous.get("status", "draft"),
                "continuity": status, "version": version,
                "findings": [finding.model_dump(mode="json") for finding in findings or []],
            }
            if self.vector_store is not None:
                identifier = f"{self.novel_id}_scene_{key}"
                if status == "current":
                    metadata = {"novel_id": self.novel_id, "kind": "scene_summary",
                                "chapter": draft.chapter, "scene": draft.scene}
                    self.vector_store.upsert([summary], [metadata], [identifier])
                else:
                    self.vector_store.delete([identifier])

    def approve_chapter(self, number: int) -> None:
        with self._change() as data:
            for key, scene in data.get("scenes", {}).items():
                if key.split(".")[0] == str(number):
                    scene["status"] = "approved"

    def add_world_rule(self, key: str, rule: str) -> None:
        with self._change() as data:
            data["world_rules"][key] = rule

    def get_world_rules(self) -> dict[str, str]:
        return self._load()["world_rules"]

    def add_timeline_event(self, chapter: int, description: str) -> None:
        with self._change() as data:
            data["timeline"].append({"chapter": chapter, "description": description, "ts": time.time()})

    def get_timeline(self) -> list[dict]:
        return self.snapshot()["timeline"]

    def add_plot_thread(self, thread: str, status: str = "open") -> None:
        with self._change() as data:
            data["plot_threads"].append({"thread": thread, "status": status})

    def get_open_plot_threads(self) -> list[str]:
        return [t["thread"] for t in self.snapshot()["plot_threads"] if t["status"] == "open"]

    def resolve_plot_thread(self, thread: str) -> None:
        with self._change() as data:
            for entry in data["plot_threads"]:
                if entry["thread"] == thread:
                    entry["status"] = "resolved"
                    return
            data["plot_threads"].append({"thread": thread, "status": "resolved"})

    # ------------------------------------------------------------ vector
    def index_chapter_summary(self, chapter: int, summary: str, metadata: dict | None = None) -> None:
        if self.vector_store is None:
            return
        meta = {"novel_id": self.novel_id, "chapter": chapter, "kind": "chapter_summary", **(metadata or {})}
        self.vector_store.add_documents([summary], [meta], [f"{self.novel_id}_ch{chapter}_summary"])

    def index_reference_chunks(self, doc_id: str, chunks: list[tuple[str, dict]], offset: int = 0) -> None:
        if self.vector_store is None:
            return
        texts, metadatas, identifiers = [], [], []
        for index, (text, metadata) in enumerate(chunks, start=offset):
            identifier = f"{doc_id}_chunk_{index}"
            texts.append(text)
            metadatas.append({**metadata, "novel_id": self.novel_id, "doc_id": doc_id, "chunk_index": index,
                              "chunk_id": identifier, "kind": "reference_document", "source_type": "upload"})
            identifiers.append(identifier)
        self.vector_store.add_documents(texts, metadatas, identifiers)

    def index_reference_chunk(self, doc_id: str, chunk_index: int, text: str, metadata: dict | None = None) -> None:
        self.index_reference_chunks(doc_id, [(text, metadata or {})], offset=chunk_index)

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
