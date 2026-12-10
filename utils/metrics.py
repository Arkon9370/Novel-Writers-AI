"""Execution counters used by offline and live evaluation runs."""
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class ExecutionCounters:
    llm_calls: int = 0
    tool_calls_attempted: int = 0
    tool_calls_succeeded: int = 0
    revision_count: int = 0


execution_counters: ContextVar[ExecutionCounters | None] = ContextVar("execution_counters", default=None)
