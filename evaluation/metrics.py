"""
evaluation/metrics.py
------------------------
Structured metrics for the benchmark (Section 34). Three tiers:

  AgentMetrics  -- named workflow checks, tool-call success, latency, failures
  NovelMetrics  -- the Quality Judge's own scores, aggregated
  SystemMetrics -- generation time, LLM calls, revision count, recovery

The demo provider returns fixed scores, so a demo report leaves quality out.
With a real model the scores are that model's opinion of its own draft. Use
evaluation/quality.py for accuracy against labelled answers. Section 34 also asks for a human
preference metric; that's collected out of band (it needs an actual
human reader) and is intentionally left as a manual field in the report,
not fabricated here.
"""
from __future__ import annotations
from pydantic import BaseModel, Field


class AgentMetrics(BaseModel):
    task_id: str
    task_success: bool
    checks: dict[str, bool] = Field(default_factory=dict)
    tool_calls_attempted: int = 0
    tool_calls_succeeded: int = 0
    agent_failures: list[str] = Field(default_factory=list)
    total_latency_seconds: float = 0.0
    node_count: int = 0

    @property
    def tool_call_success_rate(self) -> float | None:
        if self.tool_calls_attempted == 0:
            return None
        return self.tool_calls_succeeded / self.tool_calls_attempted


class NovelMetrics(BaseModel):
    task_id: str
    chapters_generated: int
    avg_plot_coherence: float = 0.0
    avg_character_consistency: float = 0.0
    avg_continuity: float = 0.0
    avg_pacing: float = 0.0
    avg_dialogue: float = 0.0
    avg_style_adherence: float = 0.0
    avg_factuality: float = 0.0
    avg_originality: float = 0.0
    avg_overall: float = 0.0
    human_preference: float | None = None  # collected out-of-band; not fabricated


class SystemMetrics(BaseModel):
    task_id: str
    generation_time_seconds: float
    llm_calls: int = 0
    revision_count: int = 0
    checkpoint_recovered: bool | None = None  # None = not applicable to this task


class BenchmarkResult(BaseModel):
    task_id: str
    category: str
    description: str
    agent: AgentMetrics
    novel: NovelMetrics | None = None
    system: SystemMetrics
    error: str | None = None


class BenchmarkReport(BaseModel):
    results: list[BenchmarkResult]
    mode: str = "unknown"
    models: dict[str, str] = Field(default_factory=dict)
    dataset_sha256: str = ""
    executed_at: str = ""

    @property
    def task_success_rate(self) -> float:
        if not self.results:
            return 0.0
        return sum(1 for r in self.results if r.agent.task_success) / len(self.results)

    @property
    def avg_latency_seconds(self) -> float:
        vals = [r.agent.total_latency_seconds for r in self.results if r.agent.task_success]
        return sum(vals) / len(vals) if vals else 0.0

    @property
    def avg_overall_quality(self) -> float | None:
        vals = [r.novel.avg_overall for r in self.results if r.novel and r.novel.avg_overall]
        return sum(vals) / len(vals) if vals else None
