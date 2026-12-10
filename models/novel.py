"""
models/novel.py
----------------
Core structured contracts shared by every agent. Nothing in this system
should pass free-form strings between agents when a schema is possible.
"""
from __future__ import annotations
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class POV(str, Enum):
    first_person = "first_person"
    third_limited = "third_limited"
    third_omniscient = "third_omniscient"


class Tense(str, Enum):
    past = "past"
    present = "present"


class NovelSpecification(BaseModel):
    """Output of the Requirement Analyzer."""
    title: str
    genre: str
    subgenre: Optional[str] = None
    tone: str = "neutral"
    target_audience: str = "adult"
    pov: POV = POV.third_limited
    tense: Tense = Tense.past
    themes: list[str] = Field(default_factory=list)
    setting: Optional[str] = None
    writing_language: str = "English"
    scenes_per_chapter: int = Field(default=1, ge=1, le=12)
    chapter_count: int = Field(default=10, ge=1, le=100)
    target_word_count: int = Field(default=40000, ge=1, le=1_000_000)
    ending_type: str = "resolved"
    style_constraints: list[str] = Field(default_factory=list)
    content_constraints: list[str] = Field(default_factory=list)
    research_queries: list[str] = Field(default_factory=list, max_length=5)
    reference_document_ids: list[str] = Field(default_factory=list)
    raw_prompt: str = ""


class PlotPoint(BaseModel):
    label: str
    description: str
    act: str  # e.g. "Act I", "Act II" — not hard-coded to exactly 3


class ChapterOutline(BaseModel):
    number: int
    title: str
    objective: str
    plot_points: list[str] = Field(default_factory=list)
    pov_character: Optional[str] = None


class StoryOutline(BaseModel):
    premise: str
    central_conflict: str
    plot_points: list[PlotPoint] = Field(default_factory=list)
    chapters: list[ChapterOutline] = Field(default_factory=list)
    ending: str


class Character(BaseModel):
    id: str
    name: str
    role: str  # protagonist, antagonist, supporting...
    age: Optional[str] = None
    appearance: str = ""
    personality: str = ""
    background: str = ""
    goals: list[str] = Field(default_factory=list)
    motivations: list[str] = Field(default_factory=list)
    fears: list[str] = Field(default_factory=list)
    flaws: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    relationships: dict[str, str] = Field(default_factory=dict)  # name -> relation
    internal_conflict: str = ""
    external_conflict: str = ""
    character_arc: str = ""
    # mutable state, updated as the novel progresses
    current_state: str = "introduced"
    current_location: Optional[str] = None
    known_facts: list[str] = Field(default_factory=list)


class WorldProfile(BaseModel):
    locations: dict[str, str] = Field(default_factory=dict)
    factions: dict[str, str] = Field(default_factory=dict)
    rules: dict[str, str] = Field(default_factory=dict)
    history: list[str] = Field(default_factory=list)


class ResearchItem(BaseModel):
    claim: str
    source: str
    url: Optional[str] = None
    document_id: Optional[str] = None
    page: Optional[int] = None
    query: str | None = None
    retrieved_at: str | None = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    kind: str = "retrieved"  # "retrieved" | "generated_interpretation" | "uncertain"


class ScenePlan(BaseModel):
    chapter: int
    scene: int
    objective: str
    characters: list[str] = Field(default_factory=list)
    location: str = ""
    conflict: str = ""
    emotional_arc: str = ""
    must_include: list[str] = Field(default_factory=list)
    continuity_constraints: list[str] = Field(default_factory=list)


class SceneOutput(BaseModel):
    chapter: int
    scene: int
    prose: str
    new_events: list[str] = Field(default_factory=list)
    character_updates: dict[str, str] = Field(default_factory=dict)  # name -> new state note
    unresolved_threads: list[str] = Field(default_factory=list)
    continuity_notes: list[str] = Field(default_factory=list)
    word_count: int = 0
    quality_overall: float = Field(default=0, ge=0, le=10)


class Finding(BaseModel):
    type: str
    description: str
    evidence: str = ""
    suggested_fix: str = ""
    severity: str = "medium"  # low | medium | high | critical


class CriticResult(BaseModel):
    agent: str
    chapter: int
    scene: int
    status: str = "completed"
    findings: list[Finding] = Field(default_factory=list)


class QualityScore(BaseModel):
    plot_coherence: float = Field(default=0, ge=0, le=10)
    character_consistency: float = Field(default=0, ge=0, le=10)
    continuity: float = Field(default=0, ge=0, le=10)
    pacing: float = Field(default=0, ge=0, le=10)
    dialogue: float = Field(default=0, ge=0, le=10)
    style_adherence: float = Field(default=0, ge=0, le=10)
    factuality: float = Field(default=0, ge=0, le=10)
    originality: float = Field(default=0, ge=0, le=10)
    overall: float = Field(default=0, ge=0, le=10)

    def below_threshold(self, thresholds: dict[str, float]) -> bool:
        for field, min_val in thresholds.items():
            if getattr(self, field, 10.0) < min_val:
                return True
        return False


class RevisionPlan(BaseModel):
    priority: list[str] = Field(default_factory=list)
    required_changes: list[str] = Field(default_factory=list)
    optional_changes: list[str] = Field(default_factory=list)
    affected_scenes: list[tuple[int, int]] = Field(default_factory=list)


class FeedbackScope(str, Enum):
    scene = "scene"
    chapter = "chapter"
    character = "character"
    subplot = "subplot"
    entire_novel = "entire_novel"


class FeedbackCategory(str, Enum):
    character = "character"
    plot = "plot"
    pacing = "pacing"
    style = "style"
    tone = "tone"
    world = "world"
    dialogue = "dialogue"
    continuity = "continuity"
    ending = "ending"
    research = "research"
    specific_scene = "specific_scene"
    global_revision = "global_revision"


class FeedbackAnalysis(BaseModel):
    """Output of the Feedback Analyzer (Section 20)."""
    category: FeedbackCategory
    scope: FeedbackScope
    priority: str = "medium"  # low | medium | high | critical
    target_chapters: list[int] = Field(default_factory=list)
    target_characters: list[str] = Field(default_factory=list)
    summary: str = ""
    preserve: list[str] = Field(default_factory=list)  # things NOT to change, e.g. "keep the dialogue"
