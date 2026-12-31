"""
agents/story_architect.py
--------------------------
Replaces the old flat "list of chapter titles" planner with a real
story architecture pass: premise, central conflict, act-flexible plot
points, and per-chapter objectives. The Utility MCP server checks the
chapter list, and a malformed outline is sent back with the exact problem.
"""
from __future__ import annotations
import json

from mcp_servers.client import call_or_local
from mcp_servers.utility_server.server import validate_structure
from models.state import NovelState
from models.novel import StoryOutline
from llm.router import get_provider, LLMError

SYSTEM = (
    "You are a professional novel architect. Design a coherent story "
    "structure appropriate to the given genre -- do not force a rigid "
    "three-act structure if the genre/scope doesn't call for it. "
    "Every chapter needs a clear objective that advances plot or character. "
    "Facts in the author's idea are canon and must not change."
)
_OUTLINE_ATTEMPTS = 3


def _structure_report(outline: StoryOutline, expected: int) -> dict:
    arguments = {"chapters_json": json.dumps([chapter.model_dump() for chapter in outline.chapters]),
                 "expected_chapter_count": expected}
    return json.loads(call_or_local("utility", "validate_structure", arguments, lambda: validate_structure(**arguments)))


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
    for _ in range(_OUTLINE_ATTEMPTS):
        outline = provider.generate_structured(prompt, SYSTEM, StoryOutline)
        outline.chapters.sort(key=lambda chapter: chapter.number)
        report = _structure_report(outline, spec.chapter_count)
        if report["valid"]:
            return {**state, "story_outline": outline, "workflow_status": "outlined"}
        prompt += (f"\nThe last outline had {report['chapter_count']} chapters and was missing numbers "
                   f"{report['missing_chapter_numbers']}. Return exactly {spec.chapter_count}, numbered from 1.\n")
    raise LLMError(f"The model did not produce an outline with {spec.chapter_count} numbered chapters. "
                   "Retry, or choose a stronger planning model.")
