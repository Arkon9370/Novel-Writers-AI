"""
llm/router.py
-------------
Routes each agent "role" (planning, writing, criticism, classification...)
to a configured Provider instance. This is what lets Section 27 (model
abstraction/routing) be real: swap config.yaml, not code.
"""
from __future__ import annotations
from functools import lru_cache

from config.settings import CONFIG
from llm.provider import Provider, OllamaProvider, MockProvider, LLMError

__all__ = ["get_provider", "LLMError"]


@lru_cache(maxsize=None)
def _build_provider(name: str) -> Provider:
    providers_cfg = CONFIG.get("llm", {}).get("providers", {})
    cfg = providers_cfg.get(name)
    if cfg is None:
        raise LLMError(f"No provider configured under llm.providers.{name}")

    kind = cfg.get("kind", "mock")
    if kind == "ollama":
        return OllamaProvider(
            base_url=cfg.get("base_url", "http://localhost:11434"),
            model=cfg.get("model", "mistral"),
            timeout=cfg.get("timeout", 120),
        )
    if kind == "mock":
        return MockProvider()
    raise LLMError(f"Unknown provider kind '{kind}' for '{name}'")


def get_provider(role: str) -> Provider:
    """
    role: one of 'planning', 'writing', 'criticism', 'classification',
    'summarization', 'research' — see config.yaml llm.routing.
    """
    routing = CONFIG.get("llm", {}).get("routing", {})
    provider_name = routing.get(role, routing.get("default", "default"))
    return _build_provider(provider_name)
