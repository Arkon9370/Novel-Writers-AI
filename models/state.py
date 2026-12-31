"""
models/state.py
----------------
The LangGraph state object. Per Rule 15 / Section 23: we do not stuff
unbounded novel text into this dict. Prose lives in the StoryBible /
scene store; this carries references, the current working unit, and
control-flow fields only.
"""
from __future__ import annotations
from typing import TypedDict, Optional, Any

from models.novel import (
    NovelSpecification, StoryOutline, Character, ScenePlan,
    SceneOutput, CriticResult, Finding, QualityScore, RevisionPlan, ResearchItem, WorldProfile,
)


class NovelState(TypedDict, total=False):
    project_id: str
    novel_id: str

    raw_prompt: str
    overrides: dict[str, Any]

    novel_specification: Optional[NovelSpecification]
    story_outline: Optional[StoryOutline]
    characters: dict[str, Character]          # name -> Character

    world: WorldProfile
    approvals: list[str]
    approval_rejected: bool
    demo_revision: bool
    feedback_job_id: str
    _feedback_targets: list[str]
    defer_bible: bool
    regenerating: bool
    prior_story: list[str]
    _last_feedback_analysis: dict
    research_context: list[ResearchItem]

    current_chapter: int
    current_scene: int
    scene_plan: Optional[ScenePlan]
    draft: Optional[SceneOutput]

    critic_results: list[CriticResult]
    quality_score: Optional[QualityScore]
    revision_plan: Optional[RevisionPlan]
    revision_count: int
    # Strongest attempt at the current scene. Revisions start from it, and it is what gets saved.
    best_draft: Optional[SceneOutput]
    best_score: Optional[QualityScore]
    best_findings: list[Finding]
    author_changes: list[str]                 # author requests that every pass must honor
    quality_decision: str                     # author's answer at the quality checkpoint

    # completed scenes this run, keyed "chapter.scene" -> SceneOutput
    completed_scenes: dict[str, SceneOutput]

    workflow_status: str
    errors: list[str]
    export_paths: dict[str, str]


def new_state(spec_seed: dict[str, Any]) -> NovelState:
    return NovelState(
        project_id=spec_seed.get("project_id", "local"),
        novel_id=spec_seed.get("novel_id", "novel-1"),
        novel_specification=None,
        story_outline=None,
        characters={},
        research_context=[],
        current_chapter=1,
        current_scene=1,
        scene_plan=None,
        draft=None,
        critic_results=[],
        quality_score=None,
        revision_plan=None,
        revision_count=0,
        best_draft=None,
        best_score=None,
        best_findings=[],
        author_changes=[],
        quality_decision="",
        completed_scenes={},
        workflow_status="idle",
        errors=[],
    )
