"""
agents/scene_planner.py
------------------------
Converts a chapter objective into a concrete, constrained scene spec
for the Writer, pulling continuity constraints from current Character
state rather than the whole novel history.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import ScenePlan
from llm.router import get_provider

SYSTEM = (
    "You are a scene planner for a novel. Convert the chapter objective "
    "into one concrete scene: who is present, where, the conflict, and "
    "the emotional arc. Respect the continuity constraints exactly."
)


def run_scene_planner(state: NovelState) -> NovelState:
    outline = state["story_outline"]
    chapter_num = state.get("current_chapter", 1)
    chapter = next((c for c in outline.chapters if c.number == chapter_num), outline.chapters[0])

    characters = state.get("characters", {})
    constraints = [
        f"{c.name} is currently: {c.current_state} at {c.current_location or 'unknown location'}"
        for c in characters.values()
    ]

    provider = get_provider("planning")
    prompt = (
        f"Chapter {chapter.number} — {chapter.title}\n"
        f"Objective: {chapter.objective}\nPlot points: {chapter.plot_points}\n"
        f"Known characters: {list(characters.keys())}\n"
        f"Continuity constraints: {constraints}\n"
    )
    plan = provider.generate_structured(prompt, SYSTEM, ScenePlan)
    plan.continuity_constraints = list(dict.fromkeys(plan.continuity_constraints + constraints))
    return {**state, "scene_plan": plan, "workflow_status": "scene_planned"}
