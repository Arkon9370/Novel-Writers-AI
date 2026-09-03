"""
mcp_servers/utility_server/server.py
----------------------------------------
Utility MCP Server. Small, dependency-free helper tools -- deliberately
scoped narrow (Section 36: MCP tools should expose only capabilities
necessary for the application, nothing that reaches outside the
sandboxed text/metadata it's given).

Run standalone:  python -m mcp_servers.utility_server.server
"""
from __future__ import annotations
import json
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("utility-server")

_WORDS_PER_MINUTE = 230


@mcp.tool()
def word_count(text: str) -> str:
    """Return the word count of the given text."""
    return str(len(text.split()))


@mcp.tool()
def calculate_reading_time(text: str, words_per_minute: int = _WORDS_PER_MINUTE) -> str:
    """Estimate reading time in minutes for the given text."""
    n_words = len(text.split())
    minutes = max(1, round(n_words / max(words_per_minute, 1)))
    return f"{minutes} min ({n_words} words)"


@mcp.tool()
def check_chapter_length(text: str, target_word_count: int, tolerance_pct: int = 20) -> str:
    """Check whether a chapter's word count falls within tolerance of a target."""
    n_words = len(text.split())
    low = target_word_count * (1 - tolerance_pct / 100)
    high = target_word_count * (1 + tolerance_pct / 100)
    status = "within_range" if low <= n_words <= high else ("too_short" if n_words < low else "too_long")
    return json.dumps({"word_count": n_words, "target": target_word_count, "status": status})


@mcp.tool()
def validate_structure(chapters_json: str, expected_chapter_count: int) -> str:
    """
    Validate a chapter-outline JSON list (each item needs at minimum
    'number', 'title', 'objective') has the expected count and no gaps.
    """
    try:
        chapters = json.loads(chapters_json)
    except json.JSONDecodeError as exc:
        return json.dumps({"valid": False, "error": f"Invalid JSON: {exc}"})

    if not isinstance(chapters, list):
        return json.dumps({"valid": False, "error": "Expected a JSON list of chapters."})

    numbers = sorted(c.get("number") for c in chapters if isinstance(c, dict))
    missing_fields = [
        i for i, c in enumerate(chapters)
        if not isinstance(c, dict) or not all(k in c for k in ("number", "title", "objective"))
    ]
    gaps = [n for n in range(1, expected_chapter_count + 1) if n not in numbers]

    valid = (
        len(chapters) == expected_chapter_count
        and not missing_fields
        and not gaps
    )
    return json.dumps({
        "valid": valid,
        "chapter_count": len(chapters),
        "expected": expected_chapter_count,
        "missing_fields_at_index": missing_fields,
        "missing_chapter_numbers": gaps,
    })


if __name__ == "__main__":
    from mcp_servers.runner import run_from_env
    run_from_env(mcp)
