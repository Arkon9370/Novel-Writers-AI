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
import os
from threading import BoundedSemaphore
from time import sleep
from abc import ABC, abstractmethod
from typing import Type, TypeVar

import requests
from pydantic import BaseModel, ValidationError
from llm import usage
from config.preferences import current_preferences
from utils.metrics import execution_counters

T = TypeVar("T", bound=BaseModel)
_REQUEST_SLOTS = BoundedSemaphore(max(1, int(os.environ.get("NOVEL_LLM_CONCURRENCY", "1"))))


class LLMError(RuntimeError):
    """Raised when a provider fails after retries."""


class Provider(ABC):
    @abstractmethod
    def generate(self, prompt: str, system: str = "") -> str:
        ...

    def _generate_structured_text(self, prompt: str, system: str, schema: dict) -> str:
        return self.generate(prompt, system=system)

    def generate_structured(self, prompt: str, system: str, schema: Type[T]) -> T:
        json_schema = schema.model_json_schema()
        full_system = (
            f"{system}\n\n"
            f"Respond ONLY with valid JSON matching this schema (no prose, no markdown fences):\n"
            f"{json.dumps(json_schema)}"
        )
        counters = execution_counters.get()
        if counters:
            counters.llm_calls += 1
        raw = self._generate_structured_text(prompt, full_system, json_schema)
        try:
            return schema.model_validate(_extract_json(raw))
        except (ValidationError, json.JSONDecodeError) as exc:
            repair_prompt = (
                f"Your previous response failed validation with error:\n{exc}\n\n"
                f"Original task:\n{prompt}\n\n"
                f"Previous response:\n{raw}\n\n"
                f"Return ONLY corrected valid JSON matching the schema."
            )
            if counters:
                counters.llm_calls += 1
            raw2 = self._generate_structured_text(repair_prompt, full_system, json_schema)
            try:
                return schema.model_validate(_extract_json(raw2))
            except (ValidationError, json.JSONDecodeError) as exc2:
                raise LLMError(f"Structured output failed twice for {schema.__name__}.") from exc2


def _extract_json(text: str) -> dict:
    text = text.strip()
    # strip markdown fences if the model added them anyway
    text = re.sub(r"^```(json)?|```$", "", text, flags=re.MULTILINE).strip()
    # find the first {...} block if there's surrounding prose
    match = re.search(r"\{.*\}", text, re.DOTALL)
    candidate = match.group(0) if match else text
    return json.loads(candidate)


def _request(url: str, payload: dict, timeout: int, headers: dict | None = None, *, provider: str) -> dict:
    max_output = payload.get("options", {}).get("num_predict") or payload.get("max_tokens") or payload["max_completion_tokens"]
    serialized = json.dumps(payload, ensure_ascii=False)
    preferences = current_preferences.get()
    attempts = preferences.attempts if preferences and preferences.attempts is not None else 3
    wait = preferences.retry_wait_seconds if preferences and preferences.retry_wait_seconds is not None else 1
    for attempt in range(attempts):
        request_id = usage.reserve(provider, payload["model"], serialized, max_output)
        data = None
        try:
            with _REQUEST_SLOTS:
                response = requests.post(url, json=payload, headers=headers, timeout=timeout, allow_redirects=False)
            if response.status_code in {429, 502, 503, 504} and attempt + 1 < attempts:
                sleep(wait * (attempt + 1))
                continue
            if response.status_code != 200:
                raise LLMError(f"Provider returned HTTP {response.status_code}.")
            data = response.json()
            return data
        except requests.ConnectionError:
            if attempt + 1 == attempts:
                raise LLMError("Could not connect to the provider.") from None
            sleep(wait * (attempt + 1))
        except (requests.RequestException, ValueError):
            raise LLMError("Provider request failed or returned invalid JSON.") from None
        finally:
            usage.finish(request_id, data)
    raise LLMError("Provider retries exhausted.")


class OllamaProvider(Provider):
    def __init__(self, base_url: str, model: str, timeout: int = 120, context_window: int = 4096,
                 max_output_tokens: int = 2048, temperature: float | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.context_window = context_window
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens

    def generate(self, prompt: str, system: str = "") -> str:
        return self._generate(prompt, system)

    def _generate_structured_text(self, prompt: str, system: str, schema: dict) -> str:
        return self._generate(prompt, system, schema)

    def _generate(self, prompt: str, system: str, schema: dict | None = None) -> str:
        payload = {"model": self.model, "prompt": prompt, "system": system, "stream": False,
                   "options": {"num_ctx": self.context_window, "num_predict": self.max_output_tokens}}
        if self.temperature is not None:
            payload["options"]["temperature"] = self.temperature
        if schema is not None:
            payload["format"] = schema
        response = _request(f"{self.base_url}/api/generate", payload, self.timeout, provider="ollama")
        try:
            return response["response"].strip()
        except (KeyError, AttributeError):
            raise LLMError("Unexpected response format from Ollama.") from None


class CloudProvider(Provider):
    def __init__(self, kind: str, model: str, key: str, timeout: int,
                 max_output_tokens: int, temperature: float | None):
        self.kind = kind
        self.model = model
        self.key = key
        self.timeout = timeout
        self.max_output_tokens = max_output_tokens
        self.temperature = temperature

    def generate(self, prompt: str, system: str = "") -> str:
        messages = [{"role": "user", "content": prompt}]
        payload = {"model": self.model, "messages": messages}
        headers = {"Authorization": f"Bearer {self.key}"}
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        try:
            if self.kind == "anthropic":
                payload.update(system=system, max_tokens=self.max_output_tokens)
                headers["anthropic-version"] = "2023-06-01"
                data = _request("https://api.anthropic.com/v1/messages", payload, self.timeout, headers, provider=self.kind)
                text = "".join(block["text"] for block in data["content"] if block["type"] == "text")
            else:
                if system:
                    messages.insert(0, {"role": "system", "content": system})
                payload["max_completion_tokens"] = self.max_output_tokens
                data = _request("https://api.openai.com/v1/chat/completions", payload, self.timeout, headers, provider=self.kind)
                text = data["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise LLMError("Provider returned an empty completion.")
            return text.strip()
        except (KeyError, IndexError, TypeError):
            raise LLMError("Provider returned an unexpected completion.") from None


class MockProvider(Provider):
    """
    Deterministic offline provider used for tests and for running the
    pipeline end-to-end without a live model server. Returns plausible
    placeholder JSON/text so the graph, validation, and control-flow can
    be exercised.
    """

    def generate(self, prompt: str, system: str = "") -> str:
        archivist = "archivist" in prompt.lower()
        # Try to detect what schema is being asked for and return
        # something plausible; generate_structured() will validate it.
        if '"title": "ContradictionCheck"' in system:
            return json.dumps({"contradictions": []})
        if '"title": "ConflictVerification"' in system:
            return json.dumps({"choice": "B", "canon_position": "", "scene_position": ""})
        if '"title": "SceneFacts"' in system:
            prose = prompt.partition("<scene>\n")[2].rpartition("\n</scene>")[0]
            first = re.split(r"(?<=[.!?])\s+", prose.strip(), maxsplit=1)[0]
            return json.dumps({"events": [first[:300]] if first else []})
        if '"title": "NovelSpecification"' in system:
            return json.dumps({
                "title": "The City of Forgotten Memories" if archivist else "The Hollow Soldier",
                "genre": "Mystery / Science Fiction" if archivist else "dark fantasy",
                "subgenre": "psychological fantasy",
                "tone": "dark",
                "target_audience": "adult",
                "pov": "third_limited",
                "tense": "past",
                "themes": ["identity", "memory", "betrayal"],
                "setting": "a city that archives its citizens’ memories" if archivist else "a war-torn empire",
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
            if archivist:
                titles = ["The Duplicate", "Borrowed Memories", "The Original Record"]
                objectives = [
                    "An archivist finds evidence of deliberate memory alteration in the city records.",
                    "The archivist confronts the custodian and learns her own past is in the ledger.",
                    "The archivist preserves the original record and decides how the city should recover it.",
                ]
            premise = re.search(r"^Original idea: (.*?)(?=^Chapters:)", prompt, flags=re.MULTILINE | re.DOTALL)
            chapters = [
                {"number": i + 1, "title": titles[i % len(titles)], "objective": objectives[i % len(objectives)],
                 "plot_points": [f"beat_{i+1}"], "pov_character": "Arin"}
                for i in range(n_chapters)
            ]
            return json.dumps({
                "premise": premise.group(1).strip() if premise else "A soldier discovers his memories were fabricated.",
                "central_conflict": "A city’s shared history versus the institution that edits it." if archivist
                else "Man vs. his own fabricated identity.",
                "plot_points": [
                    {"label": "Inciting Incident", "description": "He finds a hidden file about himself.", "act": "Act I"},
                    {"label": "Midpoint", "description": "He learns who created the memories.", "act": "Act II"},
                    {"label": "Climax", "description": "He confronts his creator.", "act": "Act III"},
                ],
                "chapters": chapters,
                "ending": "The archivist publishes the evidence and keeps a copy of both versions." if archivist
                else "He accepts a self built from false memories, choosing his own meaning over the truth.",
            })
        if '"title": "Character"' in system:
            if prompt.startswith("Create the antagonist"):
                return json.dumps({
                    "id": "kael", "name": "Kael", "role": "antagonist",
                    "personality": "Meticulous and desperate to keep order",
                    "motivations": ["protect the city's fragile peace"],
                    "relationships": {"Arin": "former subordinate"},
                    "current_location": "Blackspire",
                })
            return json.dumps({
                "id": "arin", "name": "Arin", "role": "protagonist", "age": "34",
                "appearance": "Scarred, tired eyes.", "personality": "Guarded, dutiful, quietly angry.",
                "background": "Junior archivist with access to sealed civic records." if archivist
                else "Decorated soldier, veteran of the Hollow Wars.",
                "goals": ["uncover the truth"], "motivations": ["reclaim his identity"],
                "fears": ["being nothing but a construct"], "flaws": ["compulsive control"],
                "strengths": ["discipline"], "relationships": {"Kael": "former commander"},
                "internal_conflict": "Who am I if my memories are lies?",
                "external_conflict": "Kael's faction wants him silenced.",
                "character_arc": "From obedient soldier to self-authored person.",
                "current_state": "introduced", "current_location": "Blackspire",
                "known_facts": [],
            })
        if '"title": "WorldProfile"' in system:
            return json.dumps({
                "locations": {"Blackspire archive": "Repository for the city's unaltered records"},
                "factions": {"Archivists": "Custodians of the original records"},
                "rules": {"Memory edits": "Every edit leaves a duplicate entry in the archive."},
                "history": ["A fire made the original archive inaccessible to the public."],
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
            scene_match = re.search(r"Scene:\s*(\d+)", prompt)
            scene_num = int(scene_match.group(1)) if scene_match else 1
            revised = "This is a REVISION." in prompt
            prose = (
                f"[Chapter {chapter_num}, scene {scene_num}] The archive smelled of dust and old paper. Arin ran his "
                f"fingers along the spines of the record books until he found another fragment of "
                f"evidence that contradicted everything he thought he knew.\n\n"
                f"Each discovery peeled back another layer of the lie he'd been living."
            )
            if archivist:
                beats = (
                    "Archivist Arin traced a duplicate entry in the civic memory ledger. The two copies matched "
                    "down to the hour, yet one described a fire and the other described a wedding.",
                    "The duplicated record led Arin to a shelf she had walked past for years. In the margin, "
                    "someone had pencilled in the date of her own intake.",
                    "Kael waited at the end of the archive aisle. He knew which record Arin had found "
                    "because he had written the duplicate himself.",
                    "Arin read both accounts of her childhood aloud. Kael remembered neither version. "
                    "He could still remember being ordered to file them.",
                    "The public index stayed open for one minute at every change of shift. Arin used "
                    "that minute to copy the ledger to every reading room in the city.",
                    "By evening people were bringing their own copies to the archive. Arin filed the "
                    "accounts under separate names, where the next archivist could find them.",
                )
                index = (2 * (chapter_num - 1) + scene_num - 1) % len(beats)
                prose = beats[index]
            if revised:
                prose += "\n\nArin checked the record against the index before drawing a conclusion."
            return json.dumps({
                "chapter": chapter_num, "scene": scene_num, "prose": prose,
                "new_events": [prose.split(". ", 1)[0]],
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
