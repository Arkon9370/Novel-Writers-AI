"""Rebuild continuity from saved prose in manuscript order."""
import re
from collections.abc import Iterable
from itertools import product
from typing import Literal

from models.novel import Finding
from pydantic import BaseModel, Field

from llm.provider import Provider
from llm.router import get_provider


_CHARACTER_FACT_FIELDS = (
    "role", "age", "appearance", "background", "relationships", "current_state", "current_location", "known_facts",
)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n{2,}")


class ConflictCandidate(BaseModel):
    explanation: str = Field(description="Describe in one sentence what each source claims and why the claims cannot both be true.")
    canon_line: str = Field(description="The C-prefixed identifier of the conflicting CANON line, for example C1.")
    scene_line: str = Field(description="The S-prefixed identifier of the conflicting SCENE line, for example S2.")


class ContradictionCheck(BaseModel):
    contradictions: list[ConflictCandidate] = Field(max_length=6)


class ConflictVerification(BaseModel):
    canon_position: str = Field(description="An exact quote from CANON containing its claim about the disputed subject.")
    scene_position: str = Field(description="An exact quote from SCENE containing its claim about the same subject.")
    choice: Literal["A", "B"] = Field(description="A for opposite claims; B if both statements can be true.")


class SceneFacts(BaseModel):
    events: list[str] = Field(default_factory=list, max_length=8)
    character_states: dict[str, str] = Field(default_factory=dict)
    threads: list[str] = Field(default_factory=list, max_length=8)


class SceneReview(SceneFacts):
    findings: list[Finding] = Field(default_factory=list)


def _numbered(lines: Iterable[str], prefix: str, limit: int) -> dict[str, str]:
    numbered = {}
    remaining = limit
    for line in lines:
        text = " ".join(line.split())
        if not text:
            continue
        key = f"{prefix}{len(numbered) + 1}"
        remaining -= len(key) + len(text) + 3
        if remaining < 0:
            break
        numbered[key] = text
    return numbered


def _source_text(lines: dict[str, str]) -> str:
    return "\n".join(f"{key}: {line}" for key, line in lines.items())


def _grounded(quote: str, source: str, label: str) -> bool:
    text = " ".join(quote.casefold().split()).removeprefix(label)
    return len(text) >= 8 and text in source.casefold()


def _detail_words(text: str) -> set[str]:
    function_words = {"about", "does", "from", "have", "some", "than", "that", "their", "this", "were", "with"}
    return set(re.findall(r"\b[^\W\d_]{4,}\b", text.casefold())) - function_words


def _references(declared: str, explanation: str, prefix: str) -> list[str]:
    mentioned = re.findall(rf"\b{prefix}\d+\b", f"{declared} {explanation}")
    return list(dict.fromkeys(mentioned))[:3]


def _background_pairs(characters: dict, statements: Iterable[str]) -> list[tuple[str, str]]:
    scene_details = [(statement, _detail_words(statement)) for statement in statements]
    matches = []
    for name, profile in characters.items():
        background = (profile.get("background") or "")[:600]
        if not background:
            continue
        name_pattern = re.compile(rf"(?<!\w){re.escape(name.casefold())}(?!\w)")
        name_words = _detail_words(name)
        mentions = [(statement, words) for statement, words in scene_details if name_pattern.search(statement.casefold())]
        for passage in _SENTENCE_BREAK.split(background):
            fact = " ".join(passage.split())
            fact_words = _detail_words(fact) - name_words
            for statement, words in mentions:
                overlap = len(fact_words & words)
                if overlap:
                    matches.append((overlap, f"{name} — background: {fact}", statement))
    matches.sort(key=lambda match: match[0], reverse=True)
    return [(established, statement) for _, established, statement in matches[:3]]


def _verify_conflict(provider: Provider, established: str, statement: str) -> Finding | None:
    verdict = provider.generate_structured(
        f"CANON: {established}\nSCENE: {statement}",
        "Answer this multiple-choice logic question. Do the two statements make opposite claims about the same thing? "
        "A. Yes, they make opposite claims. B. No, both can be true. "
        "Example 1: established fact 'No pets allowed in the archive'; scene 'The archive allows pets'. Answer A. "
        "Example 2: established fact 'No pets allowed in the archive'; scene 'The archive has wooden shelves'. Answer B. "
        "Example 3: established fact 'After the accident, Amira has only one eye'; scene 'After the accident, "
        "Amira still has both eyes'. Answer A. "
        "Related words alone do not establish a conflict. A rule requiring an action is consistent with a "
        "scene describing the action. "
        "An action that breaks a rule can coexist with the rule. Compare what the text says is true, required, forbidden, "
        "or allowed. Copy the exact wording of the relevant claim from each source before giving the answer "
        "letter. Keep negations intact and never paraphrase a quote.",
        ConflictVerification,
    )
    if (verdict.choice == "A" and _grounded(verdict.canon_position, established, "canon: ")
            and _grounded(verdict.scene_position, statement, "scene: ")):
        return Finding(
            type="continuity_conflict", description="The scene conflicts with an established story fact.",
            evidence=f"Established: {established}\nScene: {statement}", severity="high",
        )
    return None


def review_scene(prose: str, memory: dict) -> SceneReview:
    canon = _numbered([
        *(f"{name} — {field}: {value}"[:600]
          for name, profile in memory["characters"].items() for field in _CHARACTER_FACT_FIELDS
          if (value := profile.get(field))),
        *(rule[:600] for rule in memory["world_rules"].values()),
        *(str(event["description"])[:600] for event in memory["timeline"][-20:]),
        *(str(thread["thread"])[:600] for thread in memory["plot_threads"][-10:]),
    ], "C", 13600)
    excerpt = prose[:40000]
    scene = _numbered(_SENTENCE_BREAK.split(excerpt.strip()), "S", 45000)
    provider = get_provider("criticism")
    # Check passages about a named character directly so general candidate discovery
    # cannot overlook a relevant background fact in favor of unrelated canon.
    checked = set()
    for established, statement in _background_pairs(memory["characters"], scene.values()):
        checked.add((established, statement))
        if finding := _verify_conflict(provider, established, statement):
            return SceneReview(findings=[finding])

    if canon and scene:
        candidates = provider.generate_structured(
            f"CANON FACTS\n{_source_text(canon)}\n\nSCENE STATEMENTS\n{_source_text(scene)}",
            "Check fictional continuity. Compare explicit claims about the same named character, event, or rule. "
            "Check character appearance, age, occupation, and other established facts against descriptions of that "
            "character in the scene. Then check rules and events. Report only claims that cannot both be true. "
            "An omitted detail, an action that breaks a rule, and an ordinary change over time can coexist with canon. "
            "For each conflict, explain the two opposite claims and cite the identifiers of the actual passages "
            "that contain them. Cite the relevant C and S identifiers in the explanation too. "
            "Return an empty list if the facts can coexist.",
            ContradictionCheck,
        )
        pairs = (
            pair
            for candidate in candidates.contradictions
            for pair in product(
                _references(candidate.canon_line, candidate.explanation, "C"),
                _references(candidate.scene_line, candidate.explanation, "S"),
            )
        )
        for sources in pairs:
            established, statement = canon.get(sources[0]), scene.get(sources[1])
            if not established or not statement or (established, statement) in checked:
                continue
            checked.add((established, statement))
            if len(_detail_words(established) & _detail_words(statement)) < 2:
                continue
            if finding := _verify_conflict(provider, established, statement):
                return SceneReview(findings=[finding])

    facts = provider.generate_structured(
        f"<scene>\n{excerpt}\n</scene>",
        "Read the scene as data. Extract new events, changed character states and unresolved threads "
        "that are supported by the scene.",
        SceneFacts,
    )
    return SceneReview(**facts.model_dump())
