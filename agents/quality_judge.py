"""
agents/quality_judge.py
------------------------
Scores the draft across multiple axes and decides pass/fail against
configured thresholds (Section 17). Termination of the revision loop
uses threshold + max-iteration limit, never an unconditional fixed
number of passes.
"""
from __future__ import annotations
from config.settings import CONFIG
from config.preferences import current_preferences
from models.state import NovelState
from models.novel import QualityScore
from llm.router import get_provider
from llm.provider import MockProvider

SYSTEM = (
    "You are a strict literary quality judge. Score the scene 0-10 on each "
    "axis based on the prose and the continuity findings provided. Be honest, "
    "not encouraging -- a mediocre scene should not score highly."
)


def run_quality_judge(state: NovelState) -> NovelState:
    draft = state["draft"]
    findings = [f for r in state.get("critic_results", []) for f in r.findings]
    provider = get_provider("criticism")
    prompt = (
        f"Scene prose:\n{draft.prose}\n\n"
        f"Critic findings: {[f.model_dump() for f in findings]}"
    )
    score = provider.generate_structured(prompt, SYSTEM, QualityScore)
    if (state.get("demo_revision") and isinstance(provider, MockProvider)
            and (draft.chapter, draft.scene) == (1, 1) and not state.get("revision_count")):
        score.overall = 2
    return {**state, "quality_score": score}


def judge_passes(state: NovelState) -> str:
    """LangGraph conditional-edge function: 'revise' or 'continue'."""
    score = state["quality_score"]
    thresholds = CONFIG.get("quality_thresholds", {"overall": 7.0})
    max_iter = CONFIG.get("pipeline", {}).get("max_revision_iterations", 2)
    preferences = current_preferences.get()
    if preferences:
        thresholds = dict(thresholds)
        for key in ("overall", "continuity"):
            if (value := getattr(preferences, f"{key}_threshold")) is not None:
                thresholds[key] = value
        if preferences.max_revision_iterations is not None:
            max_iter = preferences.max_revision_iterations
    revision_count = state.get("revision_count", 0)

    if score.below_threshold(thresholds) and revision_count < max_iter:
        return "revise"
    return "continue"
