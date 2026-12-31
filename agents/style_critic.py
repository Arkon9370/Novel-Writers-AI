"""
agents/style_critic.py
--------------------------
Checks prose quality: repetition, pacing, readability, tone, POV/tense
consistency against the NovelSpecification's declared style. Scene length is
measured through the Utility MCP server, because models count words poorly.
"""
from __future__ import annotations
import json

from config.settings import CONFIG
from config.preferences import current_preferences
from evaluation.originality import originality_findings
from models.state import NovelState
from models.novel import CriticResult, Finding
from llm.router import execution_mode, get_provider
from mcp_servers.client import call_or_local
from mcp_servers.utility_server.server import check_chapter_length

SYSTEM = (
    "You are a prose style editor. Check for repetitive phrasing, pacing "
    "problems, POV/tense violations, and tonal mismatches against the "
    "declared style. Be specific -- quote the offending phrase in evidence. "
    "If the prose is solid, return an empty findings list."
)


def _length_finding(prose: str, target: int) -> Finding | None:
    # Demo prose has a fixed length, so comparing it with the requested length says nothing.
    if execution_mode() == "demo":
        return None
    arguments = {"text": prose, "target_word_count": target, "tolerance_pct": 40}
    measured = json.loads(call_or_local("utility", "check_chapter_length", arguments,
                                        lambda: check_chapter_length(**arguments)))
    if measured["status"] == "within_range":
        return None
    words = measured["word_count"]
    action = "Expand it with concrete action, dialogue, and setting" if words < target else "Tighten it"
    return Finding(
        type="length", severity="critical" if words < target * 0.4 else "high",
        description=f"The scene has {words} words. The target is about {target}.",
        suggested_fix=f"{action} to reach about {target} words. It currently has {words}.",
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

    length = max(4, min(30, CONFIG.get("evaluation", {}).get("exact_overlap_words", 12)))
    preferences = current_preferences.get()
    if preferences and preferences.exact_overlap_words is not None:
        length = preferences.exact_overlap_words
    result.findings.extend(originality_findings(draft.prose, state.get("research_context", []), length))

    if finding := _length_finding(draft.prose, spec.scene_word_target):
        result.findings.append(finding)

    results = list(state.get("critic_results", []))
    results.append(result)
    return {**state, "critic_results": results}
