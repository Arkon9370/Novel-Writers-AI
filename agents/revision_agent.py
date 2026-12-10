"""
agents/revision_agent.py
--------------------------
Consolidates critic findings (currently just continuity; more critics
plug into the same `critic_results` list later) into a targeted
revision plan scoped to the affected scene(s) only.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import RevisionPlan
from utils.metrics import execution_counters


def run_revision_agent(state: NovelState) -> NovelState:
    if counters := execution_counters.get():
        counters.revision_count += 1
    draft = state["draft"]
    findings = [f for r in state.get("critic_results", []) for f in r.findings]

    required = [f.suggested_fix or f.description for f in findings if f.severity in ("high", "critical")]
    optional = [f.suggested_fix or f.description for f in findings if f.severity in ("low", "medium")]

    plan = RevisionPlan(
        priority=["continuity"] if findings else [],
        required_changes=required or ["Improve overall prose quality per Quality Judge score."],
        optional_changes=optional,
        affected_scenes=[(draft.chapter, draft.scene)],
    )
    return {
        **state,
        "revision_plan": plan,
        "revision_count": state.get("revision_count", 0) + 1,
        "critic_results": [],  # cleared; re-populated by critics on the re-run
    }
