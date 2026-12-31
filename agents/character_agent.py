"""
agents/character_agent.py
--------------------------
Creates structured Character objects and, later in the pipeline,
applies state updates emitted by the Writer after each scene so
character knowledge/location/state stay consistent without depending
on the LLM's context window to "remember" the whole book.

Characters are stored by name, so each principal role must be a different
person. A model that casts the same person twice is asked again instead of
overwriting the earlier record.
"""
from __future__ import annotations
import re

from agents.continuity_review import statements_about
from models.state import NovelState
from models.novel import Character
from llm.router import get_provider, LLMError
from memory.factory import get_story_bible

SYSTEM = (
    "You are a character designer for a novel. Create a rich, specific, "
    "non-generic character consistent with the story outline. Avoid cliche. "
    "Facts the author states about a character are canon and must be kept."
)
_CASTING_ATTEMPTS = 3


def same_person(first: str, second: str) -> bool:
    """True when one name is contained in the other, such as "Ines" and "Ines Varga"."""
    a, b = (set(re.findall(r"\w+", name.casefold())) for name in (first, second))
    return bool(a and b) and (a <= b or b <= a)


def cast_members(names: list[str], characters: dict[str, Character]) -> dict[str, Character]:
    """Match the names in a scene plan to their records, allowing short forms."""
    return {name: member for name, member in characters.items() if any(same_person(name, item) for item in names)}


def _unique_id(character: Character, cast: dict[str, Character]) -> str:
    base = re.sub(r"\W+", "-", character.name.casefold()).strip("-") or character.role
    taken = {member.id for member in cast.values()}
    candidate, number = base, 2
    while candidate in taken:
        candidate, number = f"{base}-{number}", number + 1
    return candidate


def run_character_agent(state: NovelState, role: str = "protagonist") -> NovelState:
    spec = state["novel_specification"]
    outline = state["story_outline"]
    provider = get_provider("planning")
    # A resumed planning step may already hold this role's earlier record.
    characters = {name: member for name, member in state.get("characters", {}).items() if member.role != role}
    prompt = (
        f"Create the {role} for this novel.\n"
        f"Title: {spec.title}\nPremise: {outline.premise}\n"
        f"Author's original idea: {spec.raw_prompt[:2000]}\n"
        f"Central conflict: {outline.central_conflict}\nThemes: {spec.themes}\n"
    )
    if characters:
        cast = "\n".join(f"- {member.name} ({member.role}): {member.background[:300]}" for member in characters.values())
        prompt += f"Characters who already exist:\n{cast}\nThe {role} must be a different person with a different name.\n"

    for _ in range(_CASTING_ATTEMPTS):
        character = provider.generate_structured(prompt, SYSTEM, Character)
        character.name = character.name.strip()
        duplicate = next((name for name in characters if same_person(name, character.name)), None)
        if character.name and duplicate is None:
            break
        prompt += f"\n{character.name or 'An empty name'} cannot be the {role}. Invent a different person.\n"
    else:
        raise LLMError(f"The model did not create a separate {role}. Retry, or choose a stronger planning model.")

    # The author's own words are canon. Keep them verbatim, because a model may drop or bury a stated fact.
    stated = [sentence for sentence in statements_about(character.name, character.model_dump(), spec.raw_prompt[:2000])
              if sentence not in character.background]
    character.background = " ".join(filter(None, [*stated, character.background]))
    character.role = role
    character.id = _unique_id(character, characters)
    characters[character.name] = character
    get_story_bible(state["novel_id"]).upsert_character(character)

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
