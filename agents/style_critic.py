"""
agents/style_critic.py
--------------------------
Checks prose quality: repetition, pacing, readability, tone, POV/tense
consistency against the NovelSpecification's declared style.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import CriticResult
from llm.router import get_provider

SYSTEM = (
    "You are a prose style editor. Check for repetitive phrasing, pacing "
    "problems, POV/tense violations, and tonal mismatches against the "
    "declared style. Be specific -- quote the offending phrase in evidence. "
    "If the prose is solid, return an empty findings list."
)


def run_style_critic(state: NovelState) -> NovelState:
    draft = state["draft"]
    spec = state["novel_specification"]

    provider = get_provider("criticism")
    prompt = (
        f"Declared style: POV={spec.pov.value}, tense={spec.tense.value}, tone={spec.tone}\n\n"
        f"Scene prose:\n{draft.prose}"
    )
    result = provider.generate_structured(prompt, SYSTEM, CriticResult)
    result.agent = "style_critic"
    result.chapter = draft.chapter
    result.scene = draft.scene

    results = list(state.get("critic_results", []))
    results.append(result)
    return {**state, "critic_results": results}
