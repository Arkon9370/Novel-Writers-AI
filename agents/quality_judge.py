"""
agents/quality_judge.py
------------------------
Scores each draft, keeps the strongest attempt, and decides whether the
scene passes, needs another revision, or needs the author.

A scene passes only when it meets every configured threshold and has no
critical finding. Critical findings are reserved for problems the workflow
has verified (for example a quoted contradiction with canon), so a generous
model score cannot wave them through.
"""
from __future__ import annotations
from config.settings import CONFIG
from config.preferences import current_preferences
from models.state import NovelState
from models.novel import Finding, QualityScore
from llm.router import get_provider
from llm.provider import MockProvider

SYSTEM = (
    "You are a strict literary quality judge. Score the scene 0-10 on each "
    "axis based on the prose and the continuity findings provided. Be honest, "
    "not encouraging -- a mediocre scene should not score highly."
)


def quality_thresholds() -> dict[str, float]:
    thresholds = dict(CONFIG.get("quality_thresholds", {"overall": 7.0}))
    preferences = current_preferences.get()
    if preferences:
        for key in ("overall", "continuity"):
            if (value := getattr(preferences, f"{key}_threshold")) is not None:
                thresholds[key] = value
    return thresholds


def revision_limit() -> int:
    preferences = current_preferences.get()
    if preferences and preferences.max_revision_iterations is not None:
        return preferences.max_revision_iterations
    return CONFIG.get("pipeline", {}).get("max_revision_iterations", 2)


def meets_quality_bar(score: QualityScore | None, findings: list[Finding]) -> bool:
    if score is None:
        return False
    return not score.below_threshold(quality_thresholds()) and not any(f.severity == "critical" for f in findings)


def _rank(score: QualityScore, findings: list[Finding]) -> tuple:
    criticals = sum(finding.severity == "critical" for finding in findings)
    return meets_quality_bar(score, findings), -criticals, score.overall, score.continuity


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
    result = {**state, "quality_score": score}
    best_score = state.get("best_score")
    if best_score is None or _rank(score, findings) > _rank(best_score, state.get("best_findings", [])):
        result.update(best_draft=draft, best_score=score, best_findings=findings)
    return result


def judge_passes(state: NovelState) -> str:
    """LangGraph conditional edge: 'continue', 'revise', or 'review'."""
    if meets_quality_bar(state.get("best_score"), state.get("best_findings", [])):
        return "continue"
    if state.get("revision_count", 0) < revision_limit():
        return "revise"
    # Selected-scene revisions run without a checkpointer, so they flag the scene instead of pausing.
    preferences = current_preferences.get()
    if preferences and preferences.quality_gate == "pause" and not state.get("regenerating"):
        return "review"
    return "continue"
