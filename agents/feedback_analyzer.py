"""
agents/feedback_analyzer.py
------------------------------
Classifies natural-language user feedback (Section 19/20) so the
system can selectively regenerate only the affected scope instead of
rewriting the whole novel. This is the agent that turns:

    "The protagonist feels too heroic. Make her morally ambiguous."

into a structured target: category=character, scope=character,
target_characters=["Mira"], NOT a blind pass-through to the Writer.
"""
from __future__ import annotations
from models.state import NovelState
from models.novel import FeedbackAnalysis
from llm.router import get_provider

SYSTEM = (
    "You classify user feedback about a novel-in-progress. Determine the "
    "category, scope, priority, and which specific chapters/characters are "
    "affected. If the feedback names no specific chapter/character, infer "
    "the most likely target from the story outline and character list "
    "provided, but do not guess wildly -- if genuinely global (e.g. 'make "
    "the whole book darker'), scope should be entire_novel."
)


def run_feedback_analyzer(state: NovelState, feedback_text: str) -> FeedbackAnalysis:
    outline = state.get("story_outline")
    characters = state.get("characters", {})

    chapter_list = [f"{c.number}: {c.title} ({c.objective})" for c in outline.chapters] if outline else []
    character_list = list(characters.keys())

    provider = get_provider("classification")
    prompt = (
        f"User feedback:\n\"{feedback_text}\"\n\n"
        f"Chapters: {chapter_list}\n"
        f"Characters: {character_list}\n"
    )
    return provider.generate_structured(prompt, SYSTEM, FeedbackAnalysis)
