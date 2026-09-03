"""
tests/test_mcp_servers.py
----------------------------
Milestone-3 integration tests. These spawn each MCP server as a real
subprocess and talk to it over stdio via the official MCP client SDK --
not in-process function calls. This is the actual proof the MCP layer
works, per the project rule "do not claim MCP works unless tested."

The Research server's live-web tests are marked to tolerate network
failure (this sandbox's egress allowlist excludes search engines) --
they assert the tool *fails gracefully with a labeled error* rather
than requiring a live result, which is itself the behavior being tested
(never fabricate a source).
"""
from __future__ import annotations
import json
import shutil
import uuid

import pytest

from mcp_servers.client import MCPClient


@pytest.fixture
def utility_client():
    client = MCPClient("mcp_servers.utility_server.server")
    yield client
    client.close()


@pytest.fixture
def story_client():
    client = MCPClient("mcp_servers.story_server.server")
    yield client
    client.close()


@pytest.fixture
def knowledge_client():
    client = MCPClient("mcp_servers.knowledge_server.server")
    yield client
    client.close()


@pytest.fixture
def research_client():
    client = MCPClient("mcp_servers.research_server.server")
    yield client
    client.close()


@pytest.fixture
def novel_id():
    nid = f"test-{uuid.uuid4().hex[:8]}"
    yield nid
    shutil.rmtree(f"story_bible/{nid}_bible.json", ignore_errors=True)


# ------------------------------------------------------------- utility

def test_utility_server_lists_tools(utility_client):
    tools = utility_client.list_tools()
    assert {"word_count", "calculate_reading_time", "check_chapter_length", "validate_structure"} <= set(tools)


def test_utility_word_count_real_call(utility_client):
    result = utility_client.call_tool("word_count", {"text": "one two three four"})
    assert result.strip() == "4"


def test_utility_validate_structure(utility_client):
    chapters = json.dumps([
        {"number": 1, "title": "A", "objective": "intro"},
        {"number": 2, "title": "B", "objective": "rising"},
    ])
    result = json.loads(utility_client.call_tool(
        "validate_structure", {"chapters_json": chapters, "expected_chapter_count": 2}
    ))
    assert result["valid"] is True

    bad = json.loads(utility_client.call_tool(
        "validate_structure", {"chapters_json": chapters, "expected_chapter_count": 5}
    ))
    assert bad["valid"] is False
    assert bad["missing_chapter_numbers"] == [3, 4, 5]


# --------------------------------------------------------------- story

def test_story_server_world_rule_roundtrip(story_client, novel_id):
    story_client.call_tool("update_story_bible", {"novel_id": novel_id, "key": "tech_level", "value": "post-industrial"})
    result = story_client.call_tool("get_world_rule", {"novel_id": novel_id, "key": "tech_level"})
    assert result.strip() == "post-industrial"


def test_story_server_save_scene_and_timeline(story_client, novel_id):
    events = json.dumps(["Arin discovers the file", "Kael is introduced"])
    save_result = story_client.call_tool("save_scene", {
        "novel_id": novel_id, "chapter": 1, "scene": 1, "prose": "...", "new_events_json": events,
    })
    assert "Saved scene 1.1" in save_result

    timeline = story_client.call_tool("get_timeline", {"novel_id": novel_id})
    assert "Arin discovers the file" in timeline
    assert "Kael is introduced" in timeline


def test_story_server_get_character_not_found(story_client, novel_id):
    result = story_client.call_tool("get_character", {"novel_id": novel_id, "name": "Nobody"})
    assert "No character named" in result


# ----------------------------------------------------------- knowledge

def test_knowledge_server_search_reference_documents(knowledge_client, story_client, novel_id, tmp_path):
    ref_file = tmp_path / "notes.txt"
    ref_file.write_text("The Hollow Wars ended when the last Spire fell to the resistance.")

    # ingest via the direct pipeline (ingestion isn't itself an MCP tool in M3;
    # it's the producer that knowledge_server's tools then query)
    from ingestion.pipeline import ingest_file
    from memory.factory import get_story_bible
    result = ingest_file(ref_file, get_story_bible(novel_id), source_label="notes.txt")
    assert result["status"] == "success"

    hits = knowledge_client.call_tool(
        "search_reference_documents", {"novel_id": novel_id, "query": "Hollow Wars Spire resistance", "k": 2}
    )
    assert "notes.txt" in hits
    assert "Hollow Wars" in hits


def test_knowledge_server_no_results_is_explicit(knowledge_client, novel_id):
    result = knowledge_client.call_tool(
        "search_reference_documents", {"novel_id": novel_id, "query": "anything at all", "k": 3}
    )
    assert "No relevant" in result


# ------------------------------------------------------------ research

def test_research_server_lists_tools(research_client):
    tools = research_client.list_tools()
    assert {"search_web", "search_news", "search_articles", "search_blogs", "search_books"} <= set(tools)


def test_research_server_fails_honestly_or_returns_provenanced_results(research_client):
    """
    In an environment with normal internet access this returns real
    [n] title/snippet/URL results. In this sandbox (no search-engine
    egress) it must fail with a clearly labeled error rather than
    inventing a source -- both outcomes are acceptable; silently
    returning nothing or fabricated text is not.
    """
    result = research_client.call_tool("search_web", {"query": "test query", "max_results": 2})
    ok_fail = result.startswith("[Web search failed") or result.startswith("[No web results found]")
    ok_success = result.startswith("[1]") and "URL:" in result
    assert ok_fail or ok_success, f"Unexpected/ambiguous response: {result[:200]}"


# ------------------------------------------------------- HTTP transport

def test_server_runs_over_streamable_http_transport():
    """
    Section 38 requires MCP servers to be able to run as their own
    docker-compose containers, reachable over the network -- which means
    stdio (spawn-a-subprocess) transport alone isn't sufficient. This
    verifies the *exact same server code* also serves real MCP-over-HTTP:
    spawns utility_server with MCP_TRANSPORT=streamable-http, connects a
    real HTTP-based MCP client, and calls a tool over the wire.
    """
    import os
    import subprocess
    import sys
    import time as _time

    port = 8199
    env = {**os.environ, "MCP_TRANSPORT": "streamable-http", "MCP_PORT": str(port), "MCP_HOST": "127.0.0.1"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "mcp_servers.utility_server.server"],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        _time.sleep(2.5)  # give uvicorn time to bind
        from mcp_servers.client import MCPClient
        client = MCPClient(http_url=f"http://127.0.0.1:{port}/mcp")
        tools = client.list_tools()
        assert "word_count" in tools
        result = client.call_tool("word_count", {"text": "one two three four five"})
        assert result.strip() == "5"
        client.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
