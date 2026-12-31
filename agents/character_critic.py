"""
agents/character_critic.py
-----------------------------
Checks the drafted scene for character consistency: does each
character behave in line with their established personality, goals,
flaws, and current arc stage -- not just "is it well written" (that's
the Style Critic's job) but "is this still the same person."
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import CriticResult
from agents.character_agent import cast_members
from llm.router import get_provider

SYSTEM = (
    "You are a character consistency editor. Compare the scene against "
    "each present character's established personality, goals, motivations, "
    "flaws, and arc stage. Flag genuine inconsistencies in behavior, voice, "
    "or emotional reaction -- not stylistic preferences. If none, return "
    "an empty findings list."
)


def run_character_critic(state: NovelState) -> NovelState:
    draft = state["draft"]
    plan = state["scene_plan"]
    characters = state.get("characters", {})
    relevant = {name: member.model_dump() for name, member in cast_members(plan.characters, characters).items()}

    provider = get_provider("criticism")
    prompt = (
        f"Character profiles present in this scene: {relevant}\n\n"
        f"Scene prose:\n{draft.prose}"
    )
    result = provider.generate_structured(prompt, SYSTEM, CriticResult)
    result.agent = "character_critic"
    result.chapter = draft.chapter
    result.scene = draft.scene

    results = list(state.get("critic_results", []))
    results.append(result)
    return {**state, "critic_results": results}
