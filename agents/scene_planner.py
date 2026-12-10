"""
agents/scene_planner.py
------------------------
Converts a chapter objective into a concrete, constrained scene spec
for the Writer, pulling continuity constraints from current Character
state rather than the whole novel history.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import Character, ScenePlan
from memory.factory import get_story_bible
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

    scene_num = state.get("current_scene", 1)
    bible = get_story_bible(state["novel_id"])
    memory = bible.snapshot(before=(chapter_num, scene_num))
    characters = {name: Character.model_validate(profile) for name, profile in memory["characters"].items()}
    if not characters:
        characters = state.get("characters", {})
    world = bible.world(memory)
    if "world_history" not in memory and not world.model_dump(exclude_defaults=True) and state.get("world"):
        world = state["world"]
    prior_story = [item["description"][:300] for item in memory["timeline"][-8:]]
    constraints = [
        f"{c.name} is currently: {c.current_state} at {c.current_location or 'unknown location'}"
        for c in characters.values()
    ]

    count = state["novel_specification"].scenes_per_chapter
    provider = get_provider("planning")
    prompt = (
        f"Chapter {chapter.number} — {chapter.title}\n"
        f"Scene {scene_num} of {count} in this chapter\n"
        f"World: {world.model_dump_json()[:4000]}\n"
        f"Prior events: {prior_story}\n"
        f"Objective: {chapter.objective}\nPlot points: {chapter.plot_points}\n"
        f"Known characters: {list(characters.keys())}\n"
        f"Continuity constraints: {constraints}\n"
    )
    plan = provider.generate_structured(prompt, SYSTEM, ScenePlan)
    plan.chapter = chapter_num
    plan.scene = scene_num
    constraints += [f"World rule {name}: {rule}" for name, rule in world.rules.items()]
    constraints += [f"Earlier event: {event}" for event in prior_story]
    plan.continuity_constraints = list(dict.fromkeys(plan.continuity_constraints + constraints))
    return {**state, "scene_plan": plan, "characters": characters, "world": world,
            "prior_story": prior_story, "workflow_status": "scene_planned"}
