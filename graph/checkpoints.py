"""
graph/checkpoints.py
-----------------------
Persistent checkpointing (Section 25): every LangGraph node write is
saved to SQLite keyed by thread_id (= novel_id). If the process crashes
mid-chapter, `python main.py --resume <novel_id>` continues from the
last completed node instead of regenerating the whole novel.

Explicitly allowlists our Pydantic model modules for the checkpoint
serializer -- otherwise langgraph's msgpack serde logs a deprecation
warning on every deserialize and will refuse to load them at all in a
future version.
"""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from config.settings import CONFIG
from models import novel
from pydantic import BaseModel
from enum import Enum

_ALLOWED_MODELS = [
    (model.__module__, model.__name__)
    for model in vars(novel).values()
    if isinstance(model, type) and model.__module__ == novel.__name__
    and issubclass(model, (BaseModel, Enum))
]


def checkpoint_path() -> Path:
    return Path(CONFIG.get("checkpointing", {}).get("sqlite_path", "./checkpoints.sqlite")).resolve()


@contextmanager
def get_checkpointer():
    path = checkpoint_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    serde = JsonPlusSerializer(allowed_msgpack_modules=_ALLOWED_MODELS)
    saver = SqliteSaver(conn, serde=serde)
    saver.setup()
    try:
        yield saver
    finally:
        conn.close()
