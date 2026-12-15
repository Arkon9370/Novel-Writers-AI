from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
import yaml
from utils.resources import resource_path

ROOT = resource_path()
load_dotenv(resource_path(".env"))


def load_config(path: str | Path | None = None) -> dict:
    explicit = path or os.environ.get("NOVEL_CONFIG")
    config_path = Path(explicit) if explicit else resource_path("config.yaml")
    with config_path.open(encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    if not isinstance(config, dict):
        raise ValueError("Novel Writer configuration must be a YAML mapping.")
    if directory := os.environ.get("NOVEL_DATA_DIR"):
        data = Path(directory).expanduser().resolve()
        data.mkdir(parents=True, exist_ok=True)
        config.setdefault("database", {})["url"] = f"sqlite:///{(data / 'novel_writer.db').as_posix()}"
        config.setdefault("checkpointing", {})["sqlite_path"] = str(data / "checkpoints.sqlite")
        config.setdefault("story_bible", {})["storage_dir"] = str(data / "story_bible")
        config.setdefault("vector_store", {})["persist_directory"] = str(data / "vector_store")
        config.setdefault("export", {})["output_dir"] = str(data / "output")
    return config


CONFIG = load_config()
