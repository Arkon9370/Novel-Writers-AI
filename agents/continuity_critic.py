"""
agents/continuity_critic.py
-----------------------------
Checks the drafted scene against known character state and scene-plan
constraints for chronology, location, knowledge, and relationship
contradictions. M1 has one critic; the Judge/Revision loop is already
built so adding character_critic.py, style_critic.py, plot_critic.py,
fact_checker.py later is additive, not a redesign.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import CriticResult
from llm.router import get_provider

SYSTEM = (
    "You are a meticulous continuity editor. Compare the scene against the "
    "stated continuity constraints and known character states. Report only "
    "genuine contradictions -- do not invent issues. If there are none, "
    "return an empty findings list."
)


def run_continuity_critic(state: NovelState) -> NovelState:
    draft = state["draft"]
    plan = state["scene_plan"]
    provider = get_provider("criticism")
    prompt = (
        f"Continuity constraints: {plan.continuity_constraints}\n\n"
        f"Scene prose:\n{draft.prose}\n\n"
        f"Character updates claimed by the writer: {draft.character_updates}"
    )
    result = provider.generate_structured(prompt, SYSTEM, CriticResult)
    result.agent = "continuity_critic"
    result.chapter = draft.chapter
    result.scene = draft.scene

    results = list(state.get("critic_results", []))
    results.append(result)
    return {**state, "critic_results": results}
