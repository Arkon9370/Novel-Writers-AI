"""
mcp_servers/story_server/server.py
--------------------------------------
Story MCP Server. Exposes the Story Bible's structured store as MCP
tools: character/location/world-rule lookups and updates, timeline,
plot threads, and scene persistence.

Run standalone:  python -m mcp_servers.story_server.server
"""
from __future__ import annotations
import json
from mcp.server.mcpserver import MCPServer

from memory.factory import get_story_bible
from models.novel import Character, SceneOutput
from pydantic import TypeAdapter

mcp = MCPServer("story-server")


@mcp.tool()
def get_character(novel_id: str, name: str) -> str:
    """Return the full structured Character record for the given name, as JSON."""
    char = get_story_bible(novel_id).get_character(name)
    if char is None:
        return f"No character named '{name}' found."
    return char.model_dump_json(indent=2)


@mcp.tool()
def update_character(novel_id: str, name: str, updates_json: str) -> str:
    """
    Update fields on an existing character. `updates_json` is a JSON object
    of field->value, e.g. {"current_state": "injured", "current_location": "Blackspire"}.
    """
    bible = get_story_bible(novel_id)
    char = bible.get_character(name)
    if char is None:
        return f"No character named '{name}' found; cannot update."
    try:
        updates = json.loads(updates_json)
    except json.JSONDecodeError as exc:
        return f"Invalid updates_json: {exc}"
    updated = Character.model_validate({**char.model_dump(), **updates, "name": name, "id": char.id})
    bible.upsert_character(updated)
    return f"Updated {name}: {list(updates.keys())}"


@mcp.tool()
def get_location(novel_id: str, name: str) -> str:
    """Return world-rule/location info matching this name, if recorded."""
    bible = get_story_bible(novel_id).snapshot()
    location = bible["locations"].get(name) or bible["world_rules"].get(name)
    if location:
        return location
    return f"No recorded location/world-rule entry for '{name}'."


@mcp.tool()
def get_timeline(novel_id: str) -> str:
    """Return the full recorded timeline of events, in chapter order."""
    events = get_story_bible(novel_id).get_timeline()
    if not events:
        return "No timeline events recorded yet."
    return "\n".join(f"Ch.{e['chapter']}: {e['description']}" for e in events)


@mcp.tool()
def get_plot_threads(novel_id: str, only_open: bool = True, structured: bool = False) -> str:
    """Return open (or all) plot threads."""
    bible = get_story_bible(novel_id)
    if only_open:
        threads = bible.get_open_plot_threads()
    else:
        threads = [t["thread"] for t in bible.snapshot()["plot_threads"]]
    if structured:
        return json.dumps(threads)
    return "\n".join(threads) if threads else "No plot threads recorded."


@mcp.tool()
def get_world_rule(novel_id: str, key: str) -> str:
    """Return a specific named world rule."""
    rules = get_story_bible(novel_id).get_world_rules()
    return rules.get(key, f"No world rule found for key '{key}'.")


@mcp.tool()
def save_scene(novel_id: str, chapter: int, scene: int, prose: str, new_events_json: str = "[]") -> str:
    """
    Persist a scene's key events to the timeline and index a summary in
    the Story Bible's vector store. `new_events_json` is a JSON list of strings.
    """
    bible = get_story_bible(novel_id)
    try:
        events = TypeAdapter(list[str]).validate_json(new_events_json)
    except ValueError as exc:
        return f"Invalid new_events_json: {exc}"
    bible.record_scene(SceneOutput(chapter=chapter, scene=scene, prose=prose, new_events=events))
    return f"Saved scene {chapter}.{scene}: {len(events)} events recorded."


@mcp.tool()
def update_story_bible(novel_id: str, key: str, value: str) -> str:
    """Generic world-rule upsert -- e.g. key='magic_system', value='...'."""
    get_story_bible(novel_id).add_world_rule(key, value)
    return f"Story Bible updated: {key}"


if __name__ == "__main__":
    from mcp_servers.runner import run_from_env
    run_from_env(mcp)
