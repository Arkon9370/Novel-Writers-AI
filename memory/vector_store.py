"""
memory/vector_store.py
------------------------
Abstract vector-store interface (Section 11) so the rest of the
system never talks to ChromaDB directly. Swapping to Qdrant/Pinecone/
Weaviate later means writing one new class, not touching any agent.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
import json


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
