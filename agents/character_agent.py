"""
agents/character_agent.py
--------------------------
Creates structured Character objects and, later in the pipeline,
applies state updates emitted by the Writer after each scene so
character knowledge/location/state stay consistent without depending
on the LLM's context window to "remember" the whole book.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import Character
from llm.router import get_provider

SYSTEM = (
    "You are a character designer for a novel. Create a rich, specific, "
    "non-generic character consistent with the story outline. Avoid cliche."
)


def run_character_agent(state: NovelState, role: str = "protagonist") -> NovelState:
    spec = state["novel_specification"]
    outline = state["story_outline"]
    provider = get_provider("planning")
    prompt = (
        f"Create the {role} for this novel.\n"
        f"Title: {spec.title}\nPremise: {outline.premise}\n"
        f"Central conflict: {outline.central_conflict}\nThemes: {spec.themes}\n"
    )
    character = provider.generate_structured(prompt, SYSTEM, Character)
    characters = dict(state.get("characters", {}))
    characters[character.name] = character

    try:
        from memory.factory import get_story_bible
        get_story_bible(state.get("novel_id", "novel-1")).upsert_character(character)
    except Exception:
        pass  # Story Bible persistence is best-effort in M2; never blocks generation

    return {**state, "characters": characters, "workflow_status": "characters_created"}


def apply_character_updates(state: NovelState, updates: dict[str, str]) -> NovelState:
    """Fold Writer-emitted character_updates into the persistent Character objects."""
    characters = dict(state.get("characters", {}))
    for name, note in updates.items():
        if name in characters:
            char = characters[name]
            characters[name] = char.model_copy(update={
                "current_state": note,
                "known_facts": char.known_facts,  # extended by scene notes elsewhere if needed
            })
    return {**state, "characters": characters}
