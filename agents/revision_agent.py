"""
agents/revision_agent.py
--------------------------
Turns the strongest draft's findings into a targeted revision plan. The
Writer receives that draft along with the plan, so a revision edits the
existing scene and a failed attempt cannot replace a better one.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import RevisionPlan
from utils.metrics import execution_counters


def run_revision_agent(state: NovelState) -> NovelState:
    if counters := execution_counters.get():
        counters.revision_count += 1
    draft = state.get("best_draft") or state["draft"]
    findings = state.get("best_findings", [])
    author_changes = state.get("author_changes", [])

    ordered = sorted(findings, key=lambda f: ("critical", "high", "medium", "low").index(f.severity))
    required = [f.suggested_fix or f.description for f in ordered if f.severity in ("critical", "high")]
    optional = [f.suggested_fix or f.description for f in ordered if f.severity in ("medium", "low")]
    if not required and (score := state.get("best_score") or state.get("quality_score")):
        required = [f"Strengthen {axis.replace('_', ' ')} (scored {value:g}/10)." for axis, value in score.weakest()]

    plan = RevisionPlan(
        priority=list(dict.fromkeys(f.type for f in ordered))[:3],
        required_changes=list(dict.fromkeys(author_changes + required)),
        optional_changes=list(dict.fromkeys(optional)),
        affected_scenes=[(draft.chapter, draft.scene)],
    )
    return {
        **state,
        "draft": draft,
        "revision_plan": plan,
        "revision_count": state.get("revision_count", 0) + 1,
        "critic_results": [],  # cleared; re-populated by critics on the re-run
        "quality_decision": "",
    }
