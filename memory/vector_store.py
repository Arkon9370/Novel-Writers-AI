"""
memory/vector_store.py
------------------------
Abstract vector-store interface (Section 11) so the rest of the
system never talks to ChromaDB directly. Swapping to Qdrant/Pinecone/
Weaviate later means writing one new class, not touching any agent.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
import json
from pathlib import Path
from threading import Event, Lock, Thread

from utils.file_locks import exclusive_file_lock
from utils.logger import warn


@dataclass
class RetrievedChunk:
    text: str
    metadata: dict
    id: str
    score: float  # similarity, higher = more relevant (0..1)


class VectorStore(ABC):
    @abstractmethod
    def add_documents(self, texts: list[str], metadatas: list[dict], ids: list[str]) -> int:
        ...

    @abstractmethod
    def similarity_search(self, query: str, k: int = 5, where: dict | None = None) -> list[RetrievedChunk]:
        ...

    @abstractmethod
    def delete(self, ids: list[str]) -> None:
        ...

    @abstractmethod
    def update(self, ids: list[str], texts: list[str], metadatas: list[dict]) -> None:
        ...

    @abstractmethod
    def upsert(self, texts: list[str], metadatas: list[dict], ids: list[str]) -> None:
        ...

    @abstractmethod
    def delete_matching(self, where: dict) -> None:
        ...

    @abstractmethod
    def lookup(self, where: dict, limit: int = 100) -> list[RetrievedChunk]:
        ...

    @abstractmethod
    def count(self) -> int:
        ...

    def finish_indexing(self, timeout: float) -> bool:
        """Wait for background indexing. Stores that index synchronously are always ready."""
        return True


class ChromaVectorStore(VectorStore):
    def __init__(self, persist_directory: str, collection_name: str, embedding_function, relevance_threshold: float = 0.0):
        import chromadb
        self._client = chromadb.PersistentClient(path=persist_directory)
        self._embedding_function = embedding_function
        self._collection_name = collection_name
        self._threshold = relevance_threshold
        fingerprint = json.dumps(embedding_function.get_config(), sort_keys=True)
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            embedding_function=embedding_function,
            metadata={"hnsw:space": "cosine", "embedding_name": embedding_function.name(),
                      "embedding_settings": fingerprint},
        )
        metadata = self._collection.metadata or {}
        if metadata.get("embedding_name") and (
            metadata["embedding_name"] != embedding_function.name()
            or metadata.get("embedding_settings") != fingerprint
        ):
            raise ValueError("The vector collection uses different embedding settings. Select a new collection.")

    def close(self) -> None:
        self._client.close()

    def add_documents(self, texts: list[str], metadatas: list[dict], ids: list[str]) -> int:
        if not texts:
            return 0
        existing = set(self._collection.get(ids=ids).get("ids", []))
        new_texts, new_metas, new_ids = [], [], []
        for t, m, i in zip(texts, metadatas, ids):
            if i not in existing:
                new_texts.append(t)
                new_metas.append(m)
                new_ids.append(i)
        if new_texts:
            self._collection.add(documents=new_texts, metadatas=new_metas, ids=new_ids)
        return len(new_texts)

    def similarity_search(self, query: str, k: int = 5, where: dict | None = None) -> list[RetrievedChunk]:
        total = self._collection.count()
        if total == 0:
            return []
        k = min(k, total)
        kwargs = {"query_texts": [query], "n_results": k, "include": ["documents", "metadatas", "distances"]}
        if where:
            kwargs["where"] = where
        results = self._collection.query(**kwargs)

        out = []
        for doc, meta, dist, cid in zip(
            results["documents"][0], results["metadatas"][0], results["distances"][0], results["ids"][0]
        ):
            score = 1 - dist
            if score >= self._threshold:
                out.append(RetrievedChunk(text=doc, metadata=meta or {}, id=cid, score=round(score, 4)))
        return out

    def delete(self, ids: list[str]) -> None:
        if ids:
            self._collection.delete(ids=ids)

    def update(self, ids: list[str], texts: list[str], metadatas: list[dict]) -> None:
        self._collection.update(ids=ids, documents=texts, metadatas=metadatas)

    def upsert(self, texts: list[str], metadatas: list[dict], ids: list[str]) -> None:
        self._collection.upsert(documents=texts, metadatas=metadatas, ids=ids)

    def delete_matching(self, where: dict) -> None:
        self._collection.delete(where=where)

    def lookup(self, where: dict, limit: int = 100) -> list[RetrievedChunk]:
        items = self._collection.get(where=where, limit=limit, include=["documents", "metadatas"])
        return [RetrievedChunk(text, metadata, key, 1.0)
                for text, metadata, key in zip(items["documents"], items["metadatas"], items["ids"])]

    def count(self) -> int:
        return self._collection.count()

    def put(self, chunks: list[RetrievedChunk], vectors: dict) -> None:
        """Store chunks whose vectors are already computed."""
        if chunks:
            self._collection.upsert(ids=[chunk.id for chunk in chunks], documents=[chunk.text for chunk in chunks],
                                    metadatas=[chunk.metadata for chunk in chunks],
                                    embeddings=[vectors[chunk.id] for chunk in chunks])

    def ids(self) -> set[str]:
        return set(self._collection.get(include=[])["ids"])

    def fetch(self, ids: list[str]) -> dict[str, RetrievedChunk]:
        items = self._collection.get(ids=ids, include=["documents", "metadatas"])
        return {key: RetrievedChunk(text, metadata, key, 1.0)
                for text, metadata, key in zip(items["documents"], items["metadatas"], items["ids"])}


class HybridVectorStore(VectorStore):
    """
    Word search that is complete as soon as a document is stored, plus meaning
    search that a background thread fills in. The word index is the source of
    truth: the meaning index is derived from it and can always be rebuilt.
    """
    BATCH = 32
    SEARCH_WAIT = 3.0

    def __init__(self, words: ChromaVectorStore, meaning: ChromaVectorStore, model, lock_path: Path):
        self._words, self._meaning, self._model = words, meaning, model
        self._lock_path = lock_path
        self._state, self._writes = Lock(), Lock()
        self._idle = Event()
        self._thread: Thread | None = None
        self._again = self._stopped = self._ready = self._failed = False
        self._start_indexing()

    def _start_indexing(self) -> None:
        with self._state:
            if self._stopped or self._failed:
                return
            self._again = True
            self._idle.clear()
            if self._thread is None:
                self._thread = Thread(target=self._index, name="semantic-index", daemon=True)
                self._thread.start()

    def _index(self) -> None:
        try:
            if not self._ready:
                self._model.prepare()
                self._ready = True
            while True:
                with self._state:
                    if self._stopped or not self._again:
                        self._thread = None
                        self._idle.set()
                        return
                    self._again = False
                if self._words.ids() != self._meaning.ids():
                    # One process embeds at a time. The others then find nothing left to do.
                    with exclusive_file_lock(self._lock_path):
                        self._catch_up()
        except Exception as exc:
            warn(f"Semantic search is unavailable ({type(exc).__name__}). Reference search will match words only.")
            with self._state:
                self._failed, self._thread = True, None
                self._idle.set()

    def _catch_up(self) -> None:
        words, meaning = self._words.ids(), self._meaning.ids()
        self._meaning.delete(sorted(meaning - words))
        pending = sorted(words - meaning)
        for start in range(0, len(pending), self.BATCH):
            if self._stopped:
                return
            before = self._words.fetch(pending[start:start + self.BATCH])
            if not before:
                continue
            vectors = dict(zip(before, self._model([chunk.text for chunk in before.values()])))
            with self._writes:
                # Skip entries that were rewritten or deleted while they were being embedded.
                now = self._words.fetch(list(before))
                self._meaning.put([chunk for key, chunk in now.items() if chunk.text == before[key].text], vectors)

    def finish_indexing(self, timeout: float) -> bool:
        return self._idle.wait(timeout) and self._ready and not self._failed

    def close(self) -> None:
        with self._state:
            self._stopped = True
            thread = self._thread
        if thread:
            thread.join(timeout=15)
        self._words.close()
        self._meaning.close()

    def similarity_search(self, query: str, k: int = 5, where: dict | None = None) -> list[RetrievedChunk]:
        if self._words.count() != self._meaning.count():
            self._start_indexing()
        self._idle.wait(self.SEARCH_WAIT)
        # Shared words are the weaker signal: common words match many unrelated passages.
        rankings = [(0.5, self._words.similarity_search(query, k * 4, where))]
        if self._ready:
            rankings.append((1, self._meaning.similarity_search(query, k * 4, where)))
        fused, best = {}, {}
        for weight, ranking in rankings:
            for position, hit in enumerate(ranking):
                fused[hit.id] = fused.get(hit.id, 0) + weight / (60 + position)
                best[hit.id] = max(best.get(hit.id, 0), hit.score)
        current = self._words.fetch(list(fused)) if fused else {}
        ranked = sorted(current, key=lambda key: (-fused[key], -best[key], key))
        return [replace(current[key], score=best[key]) for key in ranked[:k]]

    def add_documents(self, texts: list[str], metadatas: list[dict], ids: list[str]) -> int:
        added = self._words.add_documents(texts, metadatas, ids)
        self._start_indexing()
        return added

    def upsert(self, texts: list[str], metadatas: list[dict], ids: list[str]) -> None:
        with self._writes:
            self._words.upsert(texts, metadatas, ids)
            self._meaning.delete(ids)
        self._start_indexing()

    def update(self, ids: list[str], texts: list[str], metadatas: list[dict]) -> None:
        with self._writes:
            self._words.update(ids, texts, metadatas)
            self._meaning.delete(ids)
        self._start_indexing()

    def delete(self, ids: list[str]) -> None:
        with self._writes:
            self._words.delete(ids)
            self._meaning.delete(ids)

    def delete_matching(self, where: dict) -> None:
        with self._writes:
            self._words.delete_matching(where)
            self._meaning.delete_matching(where)

    def lookup(self, where: dict, limit: int = 100) -> list[RetrievedChunk]:
        return self._words.lookup(where, limit)

    def count(self) -> int:
        return self._words.count()
