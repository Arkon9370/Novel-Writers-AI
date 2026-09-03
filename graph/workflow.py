"""
graph/workflow.py
------------------
Milestone-4 LangGraph StateGraph:

  requirement_analyzer -> story_architect
    -> character_agent(protagonist) -> character_agent(antagonist)
    -> research_agent -> [per-chapter subgraph] -> exporter

Per-chapter subgraph (also reused standalone for selective regeneration,
see graph/regeneration.py):

  scene_planner -> writer -> continuity_critic -> character_critic
    -> style_critic -> plot_critic -> fact_checker -> quality_judge
    --revise--> revision_agent -> writer (loop, capped)
    --continue--> save_scene

Critics run sequentially rather than fanned out in parallel: LangGraph's
concurrent-branch writes to a shared `critic_results` list need an
Annotated reducer plus an explicit reset step on every re-entry (revision
loop, next chapter, feedback-driven regeneration) to avoid stale
cross-run accumulation. Sequential keeps that reset logic in one place
(`save_scene` / `revision_agent`) instead of three; parallelizing this
chain is a documented, low-risk follow-up once the reducer/reset pattern
is worth the added complexity.
"""
from __future__ import annotations
from langgraph.graph import StateGraph, END

from models.state import NovelState
from agents.requirement_analyzer import run_requirement_analyzer
from agents.story_architect import run_story_architect
from agents.character_agent_nodes import run_protagonist_agent, run_antagonist_agent
from agents.research_agent import run_research_agent
from agents.scene_planner import run_scene_planner
from agents.writer import run_writer
from agents.continuity_critic import run_continuity_critic
from agents.character_critic import run_character_critic
from agents.style_critic import run_style_critic
from agents.plot_critic import run_plot_critic
from agents.fact_checker import run_fact_checker
from agents.quality_judge import run_quality_judge, judge_passes
from agents.revision_agent import run_revision_agent
from exporters.markdown import export_markdown
from utils.logger import warn


def save_scene(state: NovelState) -> NovelState:
    draft = state["draft"]
    scenes = dict(state.get("completed_scenes", {}))
    scenes[f"{draft.chapter}.{draft.scene}"] = draft

    # fold character updates back into persistent character state
    characters = dict(state.get("characters", {}))
    for name, note in draft.character_updates.items():
        if name in characters:
            characters[name] = characters[name].model_copy(update={"current_state": note})

    # persist via the Story MCP server (falls back to direct Story Bible
    # calls if the subprocess genuinely can't start) -- Section 12's tool
    # boundary applied to the write path, matching research_agent's read path.
    novel_id = state.get("novel_id", "novel-1")
    try:
        import json as _json
        from mcp_servers.client import get_client
        client = get_client("mcp_servers.story_server.server")
        for name, note in draft.character_updates.items():
            client.call_tool("update_character", {
                "novel_id": novel_id, "name": name,
                "updates_json": _json.dumps({"current_state": note}),
            })
        client.call_tool("save_scene", {
            "novel_id": novel_id, "chapter": draft.chapter, "scene": draft.scene,
            "prose": draft.prose, "new_events_json": _json.dumps(draft.new_events),
        })
        for thread in draft.unresolved_threads:
            client.call_tool("update_story_bible", {
                "novel_id": novel_id, "key": f"plot_thread::{thread[:40]}", "value": thread,
            })
    except Exception:
        try:
            from memory.factory import get_story_bible
            bible = get_story_bible(novel_id)
            for char in characters.values():
                bible.upsert_character(char)
            for event in draft.new_events:
                bible.add_timeline_event(draft.chapter, event)
            for thread in draft.unresolved_threads:
                bible.add_plot_thread(thread, status="open")
            summary = " ".join(draft.new_events) or draft.prose[:300]
            bible.index_chapter_summary(draft.chapter, summary)
        except Exception:
            pass  # persistence is best-effort; generation must not block on it

    # length tracking via the Utility MCP server (advisory only -- never
    # blocks generation, just surfaces a warning for the pacing dashboard).
    try:
        from mcp_servers.client import get_client
        outline = state.get("story_outline")
        target = (state["novel_specification"].target_word_count // len(outline.chapters)) if outline else 600
        util_client = get_client("mcp_servers.utility_server.server")
        result = util_client.call_tool("check_chapter_length", {
            "text": draft.prose, "target_word_count": target,
        })
        import json as _json
        parsed = _json.loads(result)
        if parsed.get("status") != "within_range":
            warn(f"Chapter {draft.chapter} length {parsed.get('status')}: {parsed.get('word_count')} words (target ~{target}).")
    except Exception:
        pass

    return {
        **state,
        "completed_scenes": scenes,
        "characters": characters,
        "current_chapter": state.get("current_chapter", 1) + 1,
        "current_scene": 1,
        "revision_count": 0,
        "revision_plan": None,
        "critic_results": [],
        "quality_score": None,
    }


def has_more_chapters(state: NovelState) -> str:
    outline = state["story_outline"]
    return "next_chapter" if state["current_chapter"] <= len(outline.chapters) else "done"


def run_exporter(state: NovelState) -> NovelState:
    path = export_markdown(state)
    return {**state, "export_paths": {"markdown": path}, "workflow_status": "done"}


def _add_chapter_subgraph_nodes(graph: StateGraph, save_scene_node: str, exit_node) -> None:
    """Shared node/edge wiring used by both the full pipeline and the
    standalone single-chapter regeneration graph."""
    graph.add_node("scene_planner", run_scene_planner)
    graph.add_node("writer", run_writer)
    graph.add_node("continuity_critic", run_continuity_critic)
    graph.add_node("character_critic", run_character_critic)
    graph.add_node("style_critic", run_style_critic)
    graph.add_node("plot_critic", run_plot_critic)
    graph.add_node("fact_checker", run_fact_checker)
    graph.add_node("quality_judge", run_quality_judge)
    graph.add_node("revision_agent", run_revision_agent)

    graph.add_edge("scene_planner", "writer")
    graph.add_edge("writer", "continuity_critic")
    graph.add_edge("continuity_critic", "character_critic")
    graph.add_edge("character_critic", "style_critic")
    graph.add_edge("style_critic", "plot_critic")
    graph.add_edge("plot_critic", "fact_checker")
    graph.add_edge("fact_checker", "quality_judge")

    graph.add_conditional_edges(
        "quality_judge", judge_passes,
        {"revise": "revision_agent", "continue": save_scene_node},
    )
    graph.add_edge("revision_agent", "writer")


def build_graph():
    graph = StateGraph(NovelState)

    graph.add_node("requirement_analyzer", run_requirement_analyzer)
    graph.add_node("story_architect", run_story_architect)
    graph.add_node("character_protagonist", run_protagonist_agent)
    graph.add_node("character_antagonist", run_antagonist_agent)
    graph.add_node("research_agent", run_research_agent)
    graph.add_node("save_scene", save_scene)
    graph.add_node("exporter", run_exporter)

    _add_chapter_subgraph_nodes(graph, "save_scene", END)

    graph.set_entry_point("requirement_analyzer")
    graph.add_edge("requirement_analyzer", "story_architect")
    graph.add_edge("story_architect", "character_protagonist")
    graph.add_edge("character_protagonist", "character_antagonist")
    graph.add_edge("character_antagonist", "research_agent")
    graph.add_edge("research_agent", "scene_planner")

    graph.add_conditional_edges(
        "save_scene", has_more_chapters,
        {"next_chapter": "scene_planner", "done": "exporter"},
    )
    graph.add_edge("exporter", END)

    return graph


def build_compiled_graph(checkpointer=None):
    graph = build_graph()
    return graph.compile(checkpointer=checkpointer)


pipeline = build_compiled_graph()

