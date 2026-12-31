"""
agents/continuity_critic.py
-----------------------------
Checks the drafted scene against known character state and scene-plan
constraints for chronology, location, knowledge, and relationship
contradictions. It then runs the same quoted-evidence check used by the
manual continuity review. A contradiction that check confirms is critical,
so the scene cannot pass until it is resolved.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import CriticResult
from agents.continuity_review import find_conflict
from llm.router import get_provider
from memory.factory import get_story_bible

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
    memory = get_story_bible(state["novel_id"]).snapshot(before=(draft.chapter, draft.scene))
    # Only the evidence check may block a scene. An unsupported opinion stays advisory.
    for finding in result.findings:
        if finding.severity == "critical":
            finding.severity = "high"
    if conflict := find_conflict(draft.prose, memory, provider, include_state=False):
        result.findings.append(conflict)

    results = list(state.get("critic_results", []))
    results.append(result)
    return {**state, "critic_results": results}
