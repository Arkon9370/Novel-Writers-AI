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
from langgraph.types import interrupt

from models.state import NovelState
from models.novel import NovelSpecification, StoryOutline
from agents.requirement_analyzer import run_requirement_analyzer
from agents.story_architect import run_story_architect
from agents.character_agent_nodes import run_protagonist_agent, run_antagonist_agent
from agents.research_agent import run_research_agent
from agents.world_agent import run_world_agent
from agents.character_agent import apply_character_updates
from memory.factory import get_story_bible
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


def save_scene(state: NovelState) -> NovelState:
    draft = state["draft"]
    if score := state.get("quality_score"):
        draft = draft.model_copy(update={"quality_overall": score.overall})
    scenes = {**state.get("completed_scenes", {}), f"{draft.chapter}.{draft.scene}": draft}
    characters = apply_character_updates(state, draft.character_updates)["characters"]
    if not state.get("defer_bible"):
        get_story_bible(state["novel_id"]).record_scene(draft, invalidate_later=state.get("regenerating", False))
    next_scene = draft.scene + 1
    chapter_done = next_scene > state["novel_specification"].scenes_per_chapter
    return {
        **state,
        "draft": draft,
        "completed_scenes": scenes,
        "characters": characters,
        "current_chapter": draft.chapter + int(chapter_done),
        "current_scene": 1 if chapter_done else next_scene,
        "revision_count": 0,
        "revision_plan": None,
        "critic_results": [],
        "quality_score": None,
    }


def _approval(state: NovelState, stage: str, **details) -> NovelState:
    if stage in state.get("approvals", []):
        response = interrupt({"stage": stage, **details})
        decision = response.get("action") if isinstance(response, dict) else response
        if decision == "reject":
            return {"approval_rejected": True, "workflow_status": "cancelled"}
        changes = response.get("changes", {}) if isinstance(response, dict) else {}
        if stage == "requirements" and changes:
            specification = NovelSpecification.model_validate(changes)
            return {"novel_specification": specification}
        if stage == "planning" and changes:
            outline = StoryOutline.model_validate(changes)
            return {"story_outline": outline}
    return {}


def review_requirements(state: NovelState) -> NovelState:
    return _approval(state, "requirements")


def review_plan(state: NovelState) -> NovelState:
    return _approval(state, "planning")


def review_chapter(state: NovelState) -> NovelState:
    return _approval(state, "chapter", chapter=state["current_chapter"] - 1)


def review_final(state: NovelState) -> NovelState:
    return _approval(state, "final")


def after_scene(state: NovelState) -> str:
    return "chapter_review" if state["current_scene"] == 1 else "scene_planner"


def after_chapter(state: NovelState) -> str:
    if state.get("approval_rejected"):
        return END
    return "research_agent" if state["current_chapter"] <= len(state["story_outline"].chapters) else "final_review"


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
    graph.add_node("world_agent", run_world_agent)
    graph.add_node("requirements_review", review_requirements)
    graph.add_node("planning_review", review_plan)
    graph.add_node("chapter_review", review_chapter)
    graph.add_node("final_review", review_final)
    graph.add_node("research_agent", run_research_agent)
    graph.add_node("save_scene", save_scene)
    graph.add_node("exporter", run_exporter)

    _add_chapter_subgraph_nodes(graph, "save_scene", END)

    graph.set_entry_point("requirement_analyzer")
    graph.add_edge("requirement_analyzer", "requirements_review")
    graph.add_conditional_edges("requirements_review", lambda s: END if s.get("approval_rejected") else "story_architect",
                                [END, "story_architect"])
    graph.add_edge("story_architect", "character_protagonist")
    graph.add_edge("character_protagonist", "character_antagonist")
    graph.add_edge("character_antagonist", "world_agent")
    graph.add_edge("world_agent", "planning_review")
    graph.add_conditional_edges("planning_review", lambda s: END if s.get("approval_rejected") else "research_agent",
                                [END, "research_agent"])
    graph.add_edge("research_agent", "scene_planner")

    graph.add_conditional_edges("save_scene", after_scene, ["chapter_review", "scene_planner"])
    graph.add_conditional_edges("chapter_review", after_chapter, [END, "research_agent", "final_review"])
    graph.add_conditional_edges("final_review", lambda s: END if s.get("approval_rejected") else "exporter",
                                [END, "exporter"])
    graph.add_edge("exporter", END)

    return graph


def build_compiled_graph(checkpointer=None):
    graph = build_graph()
    return graph.compile(checkpointer=checkpointer)


pipeline = build_compiled_graph()

