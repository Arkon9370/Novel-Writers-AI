"""User settings and discovery through operator-configured provider endpoints."""
import os

import requests
from fastapi import APIRouter

from apps.api.auth import Principal
from config.preferences import Preferences, ProviderName, current_preferences
from config.settings import CONFIG
from llm.router import default_model, execution_mode
from memory.preferences import get_preferences, save_preferences

router = APIRouter(prefix="/preferences")


@router.get("")
def preferences(principal: Principal):
    values = get_preferences(principal)
    token = current_preferences.set(values)
    try:
        mode = execution_mode()
    finally:
        current_preferences.reset(token)
    return {
        "values": values,
        "effective_mode": mode,
        "web_research_available": os.environ.get("NOVEL_WEB_RESEARCH") == "1",
        "providers": {
            kind: {
                "model": default_model(kind),
                "configured": kind == "ollama" or bool(os.environ.get(f"{kind.upper()}_API_KEY")),
                "choices": sorted({model for model in [
                    default_model(kind),
                    *(entry.get("model", "") for entry in CONFIG.get("llm", {}).get("providers", {}).values()
                      if entry.get("kind") == kind),
                ] if model}),
            }
            for kind in ("ollama", "openai", "anthropic")
        },
    }


@router.put("")
def update(values: Preferences, principal: Principal):
    save_preferences(principal, values)
    return preferences(principal)


@router.get("/models/{provider}")
def provider_models(provider: ProviderName, principal: Principal):
    headers = {}
    if provider == "ollama":
        base = os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434"
        url, list_key, name_key = f"{base.rstrip('/')}/api/tags", "models", "name"
    else:
        key = os.environ.get(f"{provider.upper()}_API_KEY")
        if not key:
            return {"models": [], "error": "This provider has no server credential configured."}
        headers["Authorization"] = f"Bearer {key}"
        if provider == "anthropic":
            headers["anthropic-version"] = "2023-06-01"
        host = "api.openai.com" if provider == "openai" else "api.anthropic.com"
        url, list_key, name_key = f"https://{host}/v1/models", "data", "id"
    try:
        response = requests.get(url, headers=headers, timeout=4, allow_redirects=False)
        if response.status_code != 200:
            return {"models": [], "error": f"The provider returned HTTP {response.status_code}."}
        models = response.json()[list_key]
        return {"models": sorted({item[name_key] for item in models if isinstance(item.get(name_key), str)})[:500]}
    except (requests.RequestException, ValueError, KeyError, AttributeError, TypeError):
        return {"models": [], "error": "The configured model provider is unavailable."}
