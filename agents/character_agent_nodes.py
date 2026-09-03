"""Thin wrappers so the Character Agent can be used as fixed-signature
LangGraph nodes for the two principal roles. Additional roles can be
added the same way, or generalized into a fan-out later."""
from __future__ import annotations
from models.state import NovelState
from agents.character_agent import run_character_agent


def run_protagonist_agent(state: NovelState) -> NovelState:
    return run_character_agent(state, role="protagonist")


def run_antagonist_agent(state: NovelState) -> NovelState:
    return run_character_agent(state, role="antagonist")
