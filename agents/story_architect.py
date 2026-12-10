"""
agents/story_architect.py
--------------------------
Replaces the old flat "list of chapter titles" planner with a real
story architecture pass: premise, central conflict, act-flexible plot
points, and per-chapter objectives.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import StoryOutline
from llm.router import get_provider, LLMError

SYSTEM = (
    "You are a professional novel architect. Design a coherent story "
    "structure appropriate to the given genre -- do not force a rigid "
    "three-act structure if the genre/scope doesn't call for it. "
    "Every chapter needs a clear objective that advances plot or character."
)


def run_story_architect(state: NovelState) -> NovelState:
    spec = state["novel_specification"]
    provider = get_provider("planning")
    prompt = (
        f"Design a story outline for:\n"
        f"Title: {spec.title}\nGenre: {spec.genre} / {spec.subgenre}\n"
        f"Tone: {spec.tone}\nThemes: {spec.themes}\nSetting: {spec.setting}\n"
        f"Original idea: {spec.raw_prompt}\n"
        f"Chapters: {spec.chapter_count}\nEnding type: {spec.ending_type}\n"
    )
    outline = provider.generate_structured(prompt, SYSTEM, StoryOutline)
    if [c.number for c in outline.chapters] != list(range(1, spec.chapter_count + 1)):
        raise LLMError("The outline must contain the requested chapters in order.")
    return {**state, "story_outline": outline, "workflow_status": "outlined"}
