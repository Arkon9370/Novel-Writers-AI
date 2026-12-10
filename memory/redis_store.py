"""
memory/redis_store.py
------------------------
Redis-backed store for ephemeral/fast-changing data (Section 22):
active workflow status per novel (for polling), background job
tracking, and the research cache (Section 29). Not for durable data --
that's memory/sql_store.py.
"""
from __future__ import annotations
import json
import os
import time
from functools import lru_cache

import redis

from config.settings import CONFIG

_JOB_TTL_SECONDS = 60 * 60 * 24  # 1 day
_CACHE_TTL_SECONDS = 60 * 60 * 6  # 6 hours, for research cache freshness (Section 29)


@lru_cache(maxsize=None)
def get_redis() -> redis.Redis:
    if url := os.environ.get("REDIS_URL"):
        return redis.Redis.from_url(url, decode_responses=True, socket_timeout=2)
    cfg = CONFIG.get("redis", {})
    return redis.Redis(
        host=cfg.get("host", "localhost"),
        port=cfg.get("port", 6379),
        db=cfg.get("db", 0),
        decode_responses=True,
        socket_timeout=2,
    )


# ---------------------------------------------------------- job status

def set_job_status(job_id: str, status: str, detail: dict | None = None) -> None:
    r = get_redis()
    payload = {"status": status, "detail": detail or {}, "updated_at": time.time()}
    r.set(f"job:{job_id}", json.dumps(payload), ex=_JOB_TTL_SECONDS)


def get_job_status(job_id: str) -> dict | None:
    r = get_redis()
    raw = r.get(f"job:{job_id}")
    return json.loads(raw) if raw else None


# ------------------------------------------------------- workflow lock

def acquire_generation_lock(novel_id: str, ttl_seconds: int = 3600) -> bool:
    """Prevent two concurrent generation runs on the same novel."""
    r = get_redis()
    return bool(r.set(f"lock:novel:{novel_id}", "1", nx=True, ex=ttl_seconds))


def release_generation_lock(novel_id: str) -> None:
    get_redis().delete(f"lock:novel:{novel_id}")


# ---------------------------------------------------------- agent activity (for UI polling)

def set_agent_activity(novel_id: str, agent: str, status: str) -> None:
    r = get_redis()
    r.hset(f"activity:{novel_id}", agent, json.dumps({"status": status, "ts": time.time()}))
    r.expire(f"activity:{novel_id}", _JOB_TTL_SECONDS)


def get_agent_activity(novel_id: str) -> dict[str, dict]:
    r = get_redis()
    raw = r.hgetall(f"activity:{novel_id}")
    return {k: json.loads(v) for k, v in raw.items()}


# --------------------------------------------------------- research cache

def cache_research(cache_key: str, value: str, ttl_seconds: int = _CACHE_TTL_SECONDS) -> None:
    get_redis().set(f"research_cache:{cache_key}", value, ex=ttl_seconds)


def get_cached_research(cache_key: str) -> str | None:
    return get_redis().get(f"research_cache:{cache_key}")
