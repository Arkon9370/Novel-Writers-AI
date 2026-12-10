from models.novel import WorldProfile
from models.state import NovelState
from llm.router import get_provider
from memory.factory import get_story_bible


def run_world_agent(state: NovelState) -> NovelState:
    spec = state["novel_specification"]
    outline = state["story_outline"]
    profile = get_provider("planning").generate_structured(
        f"Genre: {spec.genre}\nSetting: {spec.setting}\nPremise: {outline.premise}",
        "Build a fictional world with named locations, factions and consistent rules. "
        "Include institutions, history, economics and technology or magic where relevant.",
        WorldProfile,
    )
    get_story_bible(state["novel_id"]).save_world(profile)
    return {**state, "world": profile, "workflow_status": "world_built"}
