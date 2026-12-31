"""
graph/regeneration.py
------------------------
Selective regeneration (Section 18/42): given user feedback, regenerate
ONLY the chapters the Feedback Analyzer determined are affected -- never
the whole novel for a single-chapter complaint. Reuses the exact same
scene_planner -> writer -> critics -> judge -> revision chain as the
main pipeline (via graph.workflow._add_chapter_subgraph_nodes), so
regenerated chapters go through identical quality gates.
"""
from __future__ import annotations
from langgraph.graph import StateGraph, END

from models.state import NovelState
from models.novel import RevisionPlan
from agents.feedback_analyzer import run_feedback_analyzer
from graph.workflow import _add_chapter_subgraph_nodes, save_scene, run_exporter


def _build_single_chapter_graph():
    graph = StateGraph(NovelState)
    graph.add_node("save_scene", save_scene)
    _add_chapter_subgraph_nodes(graph, "save_scene", END)
    graph.set_entry_point("scene_planner")
    graph.add_edge("save_scene", END)
    return graph.compile()


_single_chapter_pipeline = _build_single_chapter_graph()


def apply_feedback(final_state: NovelState, feedback_text: str, target: tuple[int, int] | None = None) -> NovelState:
    """
    Analyze feedback, determine scope, and regenerate only the affected
    chapter(s). Chapters not named by the Feedback Analyzer are left
    completely untouched (Rule: do not regenerate unaffected chapters).
    """
    analysis = run_feedback_analyzer(final_state, feedback_text)

    outline = final_state["story_outline"]
    target_chapters = analysis.target_chapters or [c.number for c in outline.chapters]
    if analysis.scope.value == "entire_novel":
        target_chapters = [c.number for c in outline.chapters]

    targets = [target] if target else [
        (chapter, scene)
        for chapter, scene in (tuple(map(int, key.split("."))) for key in final_state.get("completed_scenes", {}))
        if chapter in target_chapters
    ]
    scenes = dict(final_state.get("completed_scenes", {}))
    characters = dict(final_state.get("characters", {}))

    # Later passes add critic findings. The author's own request must survive every one of them.
    changes = [feedback_text] + [f"Preserve: {item}" for item in analysis.preserve]
    for chapter_num, scene_num in sorted(targets):
        sub_state: NovelState = {
            **final_state,
            "current_chapter": chapter_num,
            "regenerating": True,
            "current_scene": scene_num,
            "scene_plan": None,
            "draft": None,
            "critic_results": [],
            "quality_score": None,
            "revision_count": 0,
            "best_draft": None,
            "best_score": None,
            "best_findings": [],
            "author_changes": changes,
            "revision_plan": RevisionPlan(
                priority=[analysis.category.value],
                required_changes=changes,
                affected_scenes=[(chapter_num, scene_num)],
            ),
            "characters": characters,
            "completed_scenes": scenes,
        }
        result = _single_chapter_pipeline.invoke(sub_state, config={"recursion_limit": 100})
        scenes.update(result.get("completed_scenes", {}))
        characters.update(result.get("characters", {}))

    updated_state: NovelState = {
        **final_state,
        "completed_scenes": scenes,
        "characters": characters,
    }
    export_path = run_exporter(updated_state)["export_paths"]
    updated_state["export_paths"] = export_path

    return {
        **updated_state,
        "workflow_status": "done",
        "_feedback_targets": [f"{chapter}.{scene}" for chapter, scene in targets],
        "_last_feedback_analysis": analysis.model_dump(),
    }
