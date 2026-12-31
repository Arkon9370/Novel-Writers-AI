"""Owner-scoped preferences captured when a writing job is queued."""
from contextvars import ContextVar
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROLES = ("default", "planning", "writing", "criticism", "classification", "summarization")
Role = Literal["default", "planning", "writing", "criticism", "classification", "summarization"]
ProviderName = Literal["ollama", "openai", "anthropic"]
Approval = Literal["requirements", "planning", "chapter", "final"]


class Route(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    provider: ProviderName
    model: str = Field(default="", max_length=200)


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mode: Literal["server", "demo", "local", "openai", "anthropic", "hybrid"] = "server"
    models: dict[ProviderName, str] = Field(default_factory=dict)
    routes: dict[Role, Route] = Field(default_factory=dict)
    timeout: int | None = Field(default=None, ge=5, le=600)
    context_window: int | None = Field(default=None, ge=512, le=262144)
    max_output_tokens: int | None = Field(default=None, ge=128, le=32768)
    temperature: float | None = Field(default=None, ge=0, le=1)
    attempts: int | None = Field(default=None, ge=1, le=5)
    retry_wait_seconds: float | None = Field(default=None, ge=0, le=30)
    max_revision_iterations: int | None = Field(default=None, ge=0, le=8)
    overall_threshold: float | None = Field(default=None, ge=0, le=10)
    continuity_threshold: float | None = Field(default=None, ge=0, le=10)
    quality_gate: Literal["pause", "flag"] = "pause"
    exact_overlap_words: int | None = Field(default=None, ge=4, le=30)
    max_model_requests: int | None = Field(default=None, ge=1, le=100000)
    max_model_tokens: int | None = Field(default=None, ge=1, le=100000000)
    web_research: bool = True
    chunk_size: int | None = Field(default=None, ge=100, le=5000)
    chunk_overlap: int | None = Field(default=None, ge=0, le=4999)
    chapter_count: int = Field(default=3, ge=1, le=100)
    scenes_per_chapter: int = Field(default=2, ge=1, le=12)
    target_word_count: int = Field(default=1200, ge=1, le=500000)
    approvals: list[Approval] = Field(default_factory=lambda: ["planning", "chapter"], max_length=4)
    demo_revision: bool = True
    autosave: bool = True
    theme: Literal["light", "dark"] = "light"
    export_format: Literal["markdown", "txt", "docx", "pdf", "epub"] = "markdown"

    @model_validator(mode="after")
    def validate_options(self):
        from config.settings import CONFIG

        if self.mode == "hybrid" and "default" not in self.routes:
            raise ValueError("Choose a default provider for hybrid mode.")
        if any(len(model) > 200 for model in self.models.values()):
            raise ValueError("Model names must be at most 200 characters.")
        size = self.chunk_size or CONFIG.get("ingestion", {}).get("chunk_size", 800)
        overlap = self.chunk_overlap
        if overlap is None:
            overlap = CONFIG.get("ingestion", {}).get("overlap", 100)
        if overlap >= size:
            raise ValueError("Chunk overlap must be smaller than chunk size.")
        return self


current_preferences: ContextVar[Preferences | None] = ContextVar("job_preferences", default=None)
