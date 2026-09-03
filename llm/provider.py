"""
llm/provider.py
----------------
Model abstraction. Agents never call Ollama/OpenAI/etc directly — they
call `get_provider(role)` which returns whatever the config routes that
role to, and use `.generate()` / `.generate_structured()`.

Rule 8 (never assume perfect JSON): generate_structured() validates the
response against the Pydantic schema and, on failure, retries once with
the validation error fed back to the model before giving up.
"""
from __future__ import annotations
import json
import re
from abc import ABC, abstractmethod
from typing import Type, TypeVar

import requests
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """Raised when a provider fails after retries."""


class Provider(ABC):
    @abstractmethod
    def generate(self, prompt: str, system: str = "") -> str:
        ...

    def generate_structured(self, prompt: str, system: str, schema: Type[T]) -> T:
        full_system = (
            f"{system}\n\n"
            f"Respond ONLY with valid JSON matching this schema (no prose, no markdown fences):\n"
            f"{json.dumps(schema.model_json_schema())}"
        )
        raw = self.generate(prompt, system=full_system)
        try:
            return schema.model_validate(_extract_json(raw))
        except (ValidationError, json.JSONDecodeError) as exc:
            repair_prompt = (
                f"Your previous response failed validation with error:\n{exc}\n\n"
                f"Previous response:\n{raw}\n\n"
                f"Return ONLY corrected valid JSON matching the schema."
            )
            raw2 = self.generate(repair_prompt, system=full_system)
            try:
                return schema.model_validate(_extract_json(raw2))
            except (ValidationError, json.JSONDecodeError) as exc2:
                raise LLMError(f"Structured output failed twice: {exc2}") from exc2


def _extract_json(text: str) -> dict:
    text = text.strip()
    # strip markdown fences if the model added them anyway
    text = re.sub(r"^```(json)?|```$", "", text, flags=re.MULTILINE).strip()
    # find the first {...} block if there's surrounding prose
    match = re.search(r"\{.*\}", text, re.DOTALL)
    candidate = match.group(0) if match else text
    return json.loads(candidate)


class OllamaProvider(Provider):
    def __init__(self, base_url: str, model: str, timeout: int = 120):
        self.base_url = base_url
        self.model = model
        self.timeout = timeout

    def generate(self, prompt: str, system: str = "") -> str:
        full_prompt = f"{system}\n\n{prompt}".strip() if system else prompt
        try:
            resp = requests.post(
                f"{self.base_url}/api/generate",
                json={"model": self.model, "prompt": full_prompt, "stream": False},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json()["response"].strip()
        except requests.RequestException as exc:
            raise LLMError(f"Ollama request failed: {exc}") from exc
        except KeyError:
            raise LLMError("Unexpected response format from Ollama.")


class MockProvider(Provider):
    """
    Deterministic offline provider used for tests and for running the
    pipeline end-to-end without a live model server. Returns plausible
    placeholder JSON/text so the graph, validation, and control-flow can
    be exercised.
    """

    def __init__(self):
        self.calls: list[str] = []

    def generate(self, prompt: str, system: str = "") -> str:
        self.calls.append(prompt[:80])
        # Try to detect what schema is being asked for and return
        # something plausible; generate_structured() will validate it.
        if '"title": "NovelSpecification"' in system:
            return json.dumps({
                "title": "The Hollow Soldier",
                "genre": "dark fantasy",
                "subgenre": "psychological fantasy",
                "tone": "dark",
                "target_audience": "adult",
                "pov": "third_limited",
                "tense": "past",
                "themes": ["identity", "memory", "betrayal"],
                "setting": "a war-torn empire",
                "chapter_count": 3,
                "target_word_count": 3000,
                "ending_type": "bittersweet",
                "style_constraints": [],
                "content_constraints": [],
                "reference_document_ids": [],
                "raw_prompt": prompt[:200],
            })
        if '"title": "StoryOutline"' in system:
            n_match = re.search(r"Chapters:\s*(\d+)", prompt)
            n_chapters = int(n_match.group(1)) if n_match else 3
            titles = ["The File", "The Unraveling", "The Confrontation", "The Fracture",
                      "The Reckoning", "The Descent", "The Turn", "The Truth"]
            objectives = [
                "Introduce the soldier and the anomaly.", "Memories start contradicting each other.",
                "A trusted ally is revealed to be involved.", "The soldier loses faith in his own identity.",
                "A confrontation forces a choice.", "The cost of the truth becomes clear.",
                "Old alliances shift under the weight of revelation.", "Confrontation and resolution.",
            ]
            chapters = [
                {"number": i + 1, "title": titles[i % len(titles)], "objective": objectives[i % len(objectives)],
                 "plot_points": [f"beat_{i+1}"], "pov_character": "Arin"}
                for i in range(n_chapters)
            ]
            return json.dumps({
                "premise": "A soldier discovers his memories were fabricated.",
                "central_conflict": "Man vs. his own fabricated identity.",
                "plot_points": [
                    {"label": "Inciting Incident", "description": "He finds a hidden file about himself.", "act": "Act I"},
                    {"label": "Midpoint", "description": "He learns who created the memories.", "act": "Act II"},
                    {"label": "Climax", "description": "He confronts his creator.", "act": "Act III"},
                ],
                "chapters": chapters,
                "ending": "He accepts a self built from false memories, choosing his own meaning over the truth.",
            })
        if '"title": "Character"' in system:
            return json.dumps({
                "id": "arin", "name": "Arin", "role": "protagonist", "age": "34",
                "appearance": "Scarred, tired eyes.", "personality": "Guarded, dutiful, quietly angry.",
                "background": "Decorated soldier, veteran of the Hollow Wars.",
                "goals": ["uncover the truth"], "motivations": ["reclaim his identity"],
                "fears": ["being nothing but a construct"], "flaws": ["compulsive control"],
                "strengths": ["discipline"], "relationships": {"Kael": "former commander"},
                "internal_conflict": "Who am I if my memories are lies?",
                "external_conflict": "Kael's faction wants him silenced.",
                "character_arc": "From obedient soldier to self-authored person.",
                "current_state": "introduced", "current_location": "Blackspire",
                "known_facts": [],
            })
        if '"title": "ScenePlan"' in system:
            chapter_match = re.search(r"Chapter (\d+)", prompt)
            chapter_num = int(chapter_match.group(1)) if chapter_match else 1
            return json.dumps({
                "chapter": chapter_num, "scene": 1, "objective": "Arin uncovers another piece of the truth.",
                "characters": ["Arin"], "location": "Blackspire archive",
                "conflict": "Arin vs. his own certainty", "emotional_arc": "confidence -> doubt",
                "must_include": ["a fragment of evidence"], "continuity_constraints": [],
            })
        if '"title": "SceneOutput"' in system:
            ch_match = re.search(r"Chapter:\s*(\d+)", prompt)
            chapter_num = int(ch_match.group(1)) if ch_match else 1
            prose = (
                f"[Chapter {chapter_num}] The archive smelled of dust and old paper. Arin ran his "
                f"fingers along the spines of the record books until he found another fragment of "
                f"evidence that contradicted everything he thought he knew.\n\n"
                f"Each discovery peeled back another layer of the lie he'd been living."
            )
            return json.dumps({
                "chapter": chapter_num, "scene": 1, "prose": prose,
                "new_events": [f"Arin uncovers fragment #{chapter_num}"],
                "character_updates": {"Arin": f"increasingly destabilized (chapter {chapter_num})"},
                "unresolved_threads": ["Who wrote the file?"],
                "continuity_notes": [], "word_count": len(prose.split()),
            })
        if '"title": "CriticResult"' in system:
            return json.dumps({
                "agent": "continuity_critic", "chapter": 1, "scene": 1,
                "status": "completed", "findings": [],
            })
        if '"title": "QualityScore"' in system:
            return json.dumps({
                "plot_coherence": 8.5, "character_consistency": 8.7, "continuity": 9.0,
                "pacing": 8.2, "dialogue": 7.9, "style_adherence": 8.4,
                "factuality": 9.0, "originality": 8.0, "overall": 8.4,
            })
        if '"title": "FeedbackAnalysis"' in system:
            chapter_match = re.search(r"Chapter (\d+)", prompt)
            target = [int(chapter_match.group(1))] if chapter_match else [1]
            return json.dumps({
                "category": "character", "scope": "chapter", "priority": "medium",
                "target_chapters": target, "target_characters": ["Arin"],
                "summary": "User wants a targeted revision to the identified chapter.",
                "preserve": [],
            })
        return "OK"
