"""
ingestion/embeddings.py
------------------------
Embedding functions for the reference index.

- hashing: deterministic word overlap. It needs no model and is always available.
- minilm: all-MiniLM-L6-v2 on ONNX Runtime, so a search matches meaning. It
  runs locally on the CPU and is downloaded once (about 80 MB).

memory/vector_store.py combines both for the default hybrid search.
"""
from __future__ import annotations
import hashlib
import math
import re
import os
from pathlib import Path
from typing import Protocol

from utils.file_locks import exclusive_file_lock


class EmbeddingFunction(Protocol):
    def __call__(self, input: list[str]) -> list[list[float]]:
        ...


_TOKEN_RE = re.compile(r"[a-z0-9]+")


class HashingEmbeddingFunction:
    """
    Offline, deterministic embedding: hashes each token into one of
    `dims` buckets (feature hashing), then L2-normalizes. It captures
    word overlap only, so a reworded question finds nothing useful.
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


class MiniLMEmbeddingFunction:
    """all-MiniLM-L6-v2 on ONNX Runtime. It reads the first 256 tokens of each text."""

    def __init__(self):
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
        self._model = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
        if directory := os.environ.get("NOVEL_MODEL_CACHE"):
            self._model.DOWNLOAD_PATH = Path(directory) / self._model.MODEL_NAME

    def prepare(self) -> None:
        """Download the model if needed and confirm that it runs."""
        self._model.DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)
        with exclusive_file_lock(self._model.DOWNLOAD_PATH / ".lock"):
            self._model(["ready"])

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model(input)]

    def embed_query(self, input: list[str]) -> list[list[float]]:
        return self.__call__(input)

    @staticmethod
    def name() -> str:
        return "minilm_l6_v2"

    def get_config(self) -> dict:
        return {}

    def is_legacy(self) -> bool:
        return False

    def supported_spaces(self) -> list[str]:
        return ["cosine"]

    @staticmethod
    def build_from_config(config: dict) -> "MiniLMEmbeddingFunction":
        return MiniLMEmbeddingFunction()


def get_embedding_function(cfg: dict) -> EmbeddingFunction:
    kind = cfg.get("kind", "hashing")
    if kind == "hashing":
        return HashingEmbeddingFunction(dims=cfg.get("dims", 384))
    if kind == "minilm":
        return MiniLMEmbeddingFunction()
    if kind == "sentence_transformer":
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
        return SentenceTransformerEmbeddingFunction(model_name=cfg.get("model", "all-MiniLM-L6-v2"))
    raise ValueError(f"Unknown embedding kind '{kind}'")
