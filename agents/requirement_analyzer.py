"""
agents/requirement_analyzer.py
-------------------------------
Turns a free-text prompt (+ optional structured config) into a validated
NovelSpecification. This is the only agent allowed to interpret raw user
intent into the canonical spec everything else reads from.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import NovelSpecification
from llm.router import get_provider

SYSTEM = (
    "You are a professional developmental editor turning a book idea into a "
    "structured novel specification. Infer sensible defaults for anything "
    "the user did not specify. Do not invent an unrelated story."
)


def run_requirement_analyzer(state: NovelState) -> NovelState:
    user_prompt = state.get("raw_prompt", "")
    overrides = state.get("overrides") or {}

    provider = get_provider("planning")
    prompt = f"User's novel idea:\n\"{user_prompt}\"\n\n"
    if overrides:
        prompt += f"User-specified constraints (must be respected): {overrides}\n"

    spec = provider.generate_structured(prompt, SYSTEM, NovelSpecification)
    spec = NovelSpecification.model_validate({**spec.model_dump(), **overrides, "raw_prompt": user_prompt})

    return {**state, "novel_specification": spec, "workflow_status": "requirements_analyzed"}
