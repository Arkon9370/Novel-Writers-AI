"""
agents/plot_critic.py
-------------------------
Checks plot logic: does the scene actually advance the chapter's stated
objective and plot points, are stakes/conflict present, are open threads
tracked. Reads open plot threads through the Story MCP server so it can flag
threads that are quietly dropped as well as ones newly introduced.
"""
from __future__ import annotations
import json

from mcp_servers.client import call_or_local
from memory.factory import get_story_bible
from models.state import NovelState
from models.novel import CriticResult
from llm.router import get_provider

SYSTEM = (
    "You are a plot editor. Check whether the scene advances its stated "
    "objective and plot points, whether stakes/conflict are present, and "
    "whether it contradicts or ignores currently open plot threads. Do not "
    "flag a thread as dropped just because this scene doesn't address it -- "
    "only flag genuine plot holes or contradictions."
)


def run_plot_critic(state: NovelState) -> NovelState:
    draft = state["draft"]
    plan = state["scene_plan"]
    novel_id = state.get("novel_id", "novel-1")

    open_threads = json.loads(call_or_local(
        "story", "get_plot_threads", {"novel_id": novel_id, "structured": True},
        lambda: json.dumps(get_story_bible(novel_id).get_open_plot_threads()),
    ))

    provider = get_provider("criticism")
    prompt = (
        f"Scene objective: {plan.objective}\nConflict: {plan.conflict}\n"
        f"Currently open plot threads: {open_threads}\n\n"
        f"Scene prose:\n{draft.prose}"
    )
    result = provider.generate_structured(prompt, SYSTEM, CriticResult)
    result.agent = "plot_critic"
    result.chapter = draft.chapter
    result.scene = draft.scene

    results = list(state.get("critic_results", []))
    results.append(result)
    return {**state, "critic_results": results}
