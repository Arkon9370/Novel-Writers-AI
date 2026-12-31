"""Resolve model mode and per-role routes on the server."""
from functools import lru_cache
import os

from config.settings import CONFIG
from config.preferences import current_preferences
from llm.provider import CloudProvider, LLMError, MockProvider, OllamaProvider, Provider

_JUDGING_ROLES = {"criticism", "classification"}

__all__ = ["execution_mode", "get_provider", "LLMError"]


def execution_mode() -> str:
    preferences = current_preferences.get()
    if preferences and preferences.mode != "server":
        return preferences.mode
    configured = os.environ.get("NOVEL_LLM_MODE") or CONFIG.get("llm", {}).get("mode", "configured")
    if configured in {"mock", "demo", "test"}:
        return "demo"
    if configured in {"local", "ollama"}:
        return "local"
    if configured in {"openai", "anthropic", "hybrid"}:
        return configured
    if configured != "configured":
        raise LLMError("Unknown NOVEL_LLM_MODE.")
    llm = CONFIG.get("llm", {})
    kinds = {llm.get("providers", {}).get(name, {}).get("kind", "mock")
             for name in llm.get("routing", {"default": "default"}).values()}
    if kinds == {"mock"}:
        return "demo"
    if kinds == {"ollama"}:
        return "local"
    return next(iter(kinds)) if len(kinds) == 1 else "hybrid"


@lru_cache
def _ollama(base_url, model, timeout, context, output, temperature) -> Provider:
    return OllamaProvider(base_url, model, timeout, context, output, temperature)


@lru_cache
def _mock() -> Provider:
    return MockProvider()


def _build_provider(name: str) -> Provider:
    cfg = CONFIG.get("llm", {}).get("providers", {}).get(name)
    if cfg is None:
        raise LLMError(f"Unknown configured provider '{name}'.")
    kind = cfg.get("kind", "mock")
    if kind == "mock":
        return _mock()
    return _real_provider(kind, cfg)


def _real_provider(kind: str, cfg: dict) -> Provider:
    preferences = current_preferences.get()
    if preferences:
        cfg = dict(cfg)
        for key in ("timeout", "context_window", "max_output_tokens", "temperature"):
            if (value := getattr(preferences, key)) is not None:
                cfg[key] = value
    if kind == "ollama":
        model = cfg.get("model") or default_model(kind)
        if not model:
            raise LLMError("Set OLLAMA_MODEL to an installed model.")
        return _ollama(cfg.get("base_url") or os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434",
                       model, cfg.get("timeout", 120), cfg.get("context_window", 4096), cfg.get("max_output_tokens", 2048),
                       cfg.get("temperature"))
    if kind in {"openai", "anthropic"}:
        model = cfg.get("model") or default_model(kind)
        key = os.environ.get(cfg.get("api_key_env", f"{kind.upper()}_API_KEY"))
        if not key or not model:
            raise LLMError(f"{kind.upper()} model and API key are required.")
        return CloudProvider(kind, model, key, cfg.get("timeout", 120), cfg.get("max_output_tokens", 2048),
                             cfg.get("temperature"))
    raise LLMError(f"Unknown provider kind '{kind}'.")


def default_model(kind: str) -> str:
    return os.environ.get(f"{kind.upper()}_MODEL") or ""


def get_provider(role: str) -> Provider:
    provider = _route(role)
    if role in _JUDGING_ROLES and isinstance(provider, OllamaProvider) and provider.temperature is None:
        # A verdict should not change between two readings of the same text.
        return _ollama(provider.base_url, provider.model, provider.timeout, provider.context_window,
                       provider.max_output_tokens, 0)
    return provider


def _route(role: str) -> Provider:
    preferences = current_preferences.get()
    if preferences and preferences.mode != "server":
        mode = preferences.mode
        if mode == "demo":
            return _mock()
        if mode == "hybrid":
            route = preferences.routes.get(role, preferences.routes["default"])
            kind, model = route.provider, route.model
        else:
            kind, model = ("ollama" if mode == "local" else mode), ""
        return _real_provider(kind, {"model": model or preferences.models.get(kind)})
    mode = execution_mode()
    forced = os.environ.get("NOVEL_LLM_MODE") or CONFIG.get("llm", {}).get("mode")
    if forced in {"local", "ollama", "openai", "anthropic"}:
        return _real_provider("ollama" if mode == "local" else mode, {})
    if mode == "demo":
        return _mock()
    routes = CONFIG.get("llm", {}).get("routing", {})
    provider = _build_provider(routes.get(role, routes.get("default", "default")))
    if isinstance(provider, MockProvider):
        raise LLMError("Explicitly configure a real provider for every hybrid route.")
    return provider
