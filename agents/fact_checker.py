"""
agents/fact_checker.py
--------------------------
Checks any real-world factual claims in the scene (dates, technologies,
historical/scientific assertions -- not the story's own invented
worldbuilding) against the retrieved research_context. Per Section 9/16:
uses research tools rather than guessing, and explicitly distinguishes
retrieved fact from unverifiable assertion.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import CriticResult
from llm.router import get_provider

SYSTEM = (
    "You are a fact checker for a novel. Identify any claims in the scene "
    "that assert real-world facts (as opposed to the story's own invented "
    "fictional worldbuilding). For each such claim, check whether it is "
    "supported by the provided research context. If a real-world claim has "
    "no supporting research and cannot be verified, flag it with severity "
    "'medium' and note it as unverified -- do not flag invented fictional "
    "details (magic systems, invented places, invented characters) as facts "
    "needing verification."
)


def run_fact_checker(state: NovelState) -> NovelState:
    draft = state["draft"]
    research = state.get("research_context", [])
    research_block = "\n".join(f"- {r.claim} (source: {r.source}, kind: {r.kind})" for r in research) or "None available."

    provider = get_provider("criticism")
    prompt = (
        f"Available research context:\n{research_block}\n\n"
        f"Scene prose:\n{draft.prose}"
    )
    result = provider.generate_structured(prompt, SYSTEM, CriticResult)
    result.agent = "fact_checker"
    result.chapter = draft.chapter
    result.scene = draft.scene

    results = list(state.get("critic_results", []))
    results.append(result)
    return {**state, "critic_results": results}
