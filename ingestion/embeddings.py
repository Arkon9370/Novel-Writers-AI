"""
ingestion/embeddings.py
------------------------
Embedding abstraction. Production should plug in a real sentence
embedding model (SentenceTransformers, an API embedding endpoint, etc).
This sandbox environment has no network access to model hubs, so the
default here is a deterministic, dependency-free hashing embedding
(a bag-of-words feature-hashing vector, cosine-comparable) -- good
enough to prove the retrieval pipeline end-to-end without a live
model, and swapped for a real embedder via one config flag in
production.
"""
from __future__ import annotations
import hashlib
import math
import re
from typing import Protocol


class EmbeddingFunction(Protocol):
    def __call__(self, input: list[str]) -> list[list[float]]:
        ...


_TOKEN_RE = re.compile(r"[a-z0-9]+")


class HashingEmbeddingFunction:
    """
    Offline, deterministic embedding: hashes each token into one of
    `dims` buckets (feature hashing), then L2-normalizes. Captures
    lexical overlap well enough for retrieval smoke tests; NOT a
    substitute for a real semantic embedding model in production.
    """

    def __init__(self, dims: int = 384):
        self.dims = dims

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dims
        for token in _TOKEN_RE.findall(text.lower()):
            h = int(hashlib.md5(token.encode()).hexdigest(), 16)
            idx = h % self.dims
            sign = 1.0 if (h // self.dims) % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in input]

    def embed_query(self, input: list[str]) -> list[list[float]]:
        return self.__call__(input)

    # -- chromadb EmbeddingFunction protocol requirements --
    @staticmethod
    def name() -> str:
        return "hashing_embedding"

    def get_config(self) -> dict:
        return {"dims": self.dims}

    def is_legacy(self) -> bool:
        return False

    def supported_spaces(self) -> list[str]:
        return ["cosine"]

    @staticmethod
    def build_from_config(config: dict) -> "HashingEmbeddingFunction":
        return HashingEmbeddingFunction(dims=config.get("dims", 384))


def get_embedding_function(cfg: dict) -> EmbeddingFunction:
    kind = cfg.get("kind", "hashing")
    if kind == "hashing":
        return HashingEmbeddingFunction(dims=cfg.get("dims", 384))
    if kind == "sentence_transformer":
        # Production path -- requires network access to a model hub.
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
        return SentenceTransformerEmbeddingFunction(model_name=cfg.get("model", "all-MiniLM-L6-v2"))
    raise ValueError(f"Unknown embedding kind '{kind}'")
