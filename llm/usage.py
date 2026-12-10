"""Durable model request limits and provider-reported usage."""
from contextvars import ContextVar
import os

from sqlalchemy import func, select

from config.settings import CONFIG
from config.preferences import current_preferences
from memory.sql_models import GenerationJob, ModelRequest
from memory.sql_store import session_scope

job_context: ContextVar[str | None] = ContextVar("model_job_id", default=None)


class BudgetExceeded(RuntimeError):
    pass


def reserve(provider: str, model: str, prompt: str, maximum_output: int) -> str | None:
    job_id = job_context.get()
    if job_id is None:
        return None
    try:
        from langgraph.config import get_config
        agent = get_config().get("metadata", {}).get("langgraph_node", "unknown")
    except (RuntimeError, LookupError):
        agent = "unknown"
    limit = int(os.environ.get("NOVEL_MAX_MODEL_REQUESTS", "400"))
    token_limit = int(os.environ.get("NOVEL_MAX_MODEL_TOKENS", "0"))
    preferences = current_preferences.get()
    if preferences:
        if preferences.max_model_requests is not None:
            limit = min(limit, preferences.max_model_requests)
        if preferences.max_model_tokens is not None:
            token_limit = min(token_limit, preferences.max_model_tokens) if token_limit else preferences.max_model_tokens
    # Reserve one token per UTF-8 byte, with overhead for provider framing.
    reservation = len(prompt.encode("utf-8")) + maximum_output + 256
    with session_scope() as session:
        session.scalar(select(GenerationJob).where(GenerationJob.id == job_id).with_for_update())
        count, used = session.execute(
            select(func.count(ModelRequest.id), func.coalesce(func.sum(ModelRequest.reserved_tokens), 0))
            .where(ModelRequest.job_id == job_id)
        ).one()
        if count >= limit or (token_limit and used + reservation > token_limit):
            raise BudgetExceeded("Configured model request or token budget reached.")
        request = ModelRequest(job_id=job_id, agent=agent, provider=provider, model=model,
                               reserved_tokens=reservation)
        session.add(request)
        session.flush()
        return request.id


def finish(request_id: str | None, payload: dict | None) -> None:
    if request_id is None:
        return
    with session_scope() as session:
        request = session.get(ModelRequest, request_id)
        if not payload:
            request.status = "failed"
            return
        usage = payload.get("usage", {})
        request.input_tokens = usage.get("input_tokens", usage.get("prompt_tokens", payload.get("prompt_eval_count", 0)))
        request.output_tokens = usage.get("output_tokens",
                                         usage.get("completion_tokens", payload.get("eval_count", 0)))
        request.status = "completed"
        actual = request.input_tokens + request.output_tokens
        if actual:
            request.reserved_tokens = actual
        rates = CONFIG.get("llm", {}).get("pricing_per_million", {}).get(request.model)
        if rates and actual:
            request.estimated_cost = (request.input_tokens * rates["input"] + request.output_tokens * rates["output"]) / 1_000_000


def summarize(job_id: str) -> dict:
    with session_scope() as session:
        stats = session.execute(select(
            ModelRequest.agent, func.count(ModelRequest.id), func.sum(ModelRequest.input_tokens),
            func.sum(ModelRequest.output_tokens), func.sum(ModelRequest.estimated_cost),
        ).where(ModelRequest.job_id == job_id).group_by(ModelRequest.agent)).all()
    return {agent: {"requests": count, "input_tokens": input_tokens, "output_tokens": output_tokens,
                    "estimated_cost": cost}
            for agent, count, input_tokens, output_tokens, cost in stats}
