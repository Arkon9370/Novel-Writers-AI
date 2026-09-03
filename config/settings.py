from __future__ import annotations
import os
import yaml
from pathlib import Path


def load_config(path: str = "config.yaml") -> dict:
    cfg_path = Path(path)
    if not cfg_path.exists():
        cfg_path = Path(__file__).parent.parent / "config.yaml"
    with open(cfg_path, "r") as f:
        cfg = yaml.safe_load(f)

    # env overrides for provider selection, e.g. NOVEL_LLM_MODE=ollama|mock
    mode = os.environ.get("NOVEL_LLM_MODE")
    if mode:
        for prov in cfg.get("llm", {}).get("providers", {}).values():
            pass  # explicit provider kinds win; mode is only a documented convention here
    return cfg


CONFIG = load_config()
