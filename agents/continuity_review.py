"""Rebuild continuity from saved prose in manuscript order."""
import re
from collections import Counter
from collections.abc import Iterable
from itertools import product
from typing import Literal

from models.novel import Finding
from pydantic import BaseModel, Field

from llm.provider import Provider
from llm.router import get_provider


_CHARACTER_FACT_FIELDS = (
    "role", "age", "appearance", "background", "personality", "relationships", "current_state", "current_location", "known_facts",
)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n{2,}")
_DIALOGUE = re.compile(r"[\"“][^\"”]*[\"”]?")
_TITLES = {"the", "mrs", "miss", "sir", "lady", "lord", "doctor", "captain", "professor", "father", "mother"}
_PRONOUNS = {
    "she": {"she", "her", "hers", "herself"},
    "he": {"he", "him", "his", "himself"},
    "they": {"they", "them", "their", "theirs", "themself", "themselves"},
    "first": {"i", "me", "my", "mine", "myself"},
}
_MAX_DIRECT_CHECKS = 6
_FUNCTION_WORDS = set(
    "about all and any are but can did does for from had has have her him his how its not now off our out she some than "
    "that the their them they this too was were who why with you".split())


class ConflictCandidate(BaseModel):
    explanation: str = Field(description="Describe in one sentence what each source claims and why the claims cannot both be true.")
    canon_line: str = Field(description="The C-prefixed identifier of the conflicting CANON line, for example C1.")
    scene_line: str = Field(description="The S-prefixed identifier of the conflicting SCENE line, for example S2.")


class ContradictionCheck(BaseModel):
    contradictions: list[ConflictCandidate] = Field(max_length=6)


class FitAnswer(BaseModel):
    answer: Literal["A", "B", "C"]


class Coexistence(BaseModel):
    fact_means: str = Field(description="What the FACT says is true, required or impossible. One short sentence.")
    scene_means: str = Field(description="What the SCENE says happens or is true. One short sentence.")
    both_possible: bool = Field(description="True if the SCENE could happen while the FACT stays true. "
                                            "False if the FACT makes the SCENE impossible.")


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


def _detail_words(text: str) -> set[str]:
    """Return the words that carry detail, in the singular so that "hand" matches "hands"."""
    words = set(re.findall(r"\b[^\W\d_]{3,}\b", text.casefold())) - _FUNCTION_WORDS
    return {word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word for word in words}


def _references(declared: str, explanation: str, prefix: str) -> list[str]:
    mentioned = re.findall(rf"\b{prefix}\d+\b", f"{declared} {explanation}")
    return list(dict.fromkeys(mentioned))[:3]


def _aliases(characters: dict) -> dict[str, re.Pattern]:
    """Match full names plus any single name part that identifies one character."""
    parts = {name: [part for part in re.findall(r"\w+", name.casefold()) if len(part) > 2 and part not in _TITLES]
             for name in characters}
    owners = Counter(part for names in parts.values() for part in set(names))
    patterns = {}
    for name, names in parts.items():
        options = [re.escape(name.casefold()), *(re.escape(part) for part in names if owners[part] == 1)]
        patterns[name] = re.compile(rf"(?<!\w)(?:{'|'.join(options)})(?!\w)")
    return patterns


def _pronoun_group(profile: dict) -> str | None:
    """Infer the pronouns a profile uses. Return None when the profile does not settle it."""
    text = " ".join(str(profile.get(field) or "") for field in ("appearance", "personality", "background", "character_arc"))
    words = Counter(re.findall(r"\w+", text.casefold()))
    counts = {group: sum(words[word] for word in forms) for group, forms in _PRONOUNS.items() if group != "first"}
    ranked = sorted(counts, key=counts.get, reverse=True)
    return ranked[0] if counts[ranked[0]] > counts[ranked[1]] else None


def _subjects(characters: dict, statements: Iterable[str]) -> list[tuple[str, str, str | None]]:
    """Pair each statement with the characters it describes as (statement, name, pronoun used)."""
    aliases = _aliases(characters)
    groups = {name: _pronoun_group(profile) for name, profile in characters.items()}
    protagonist = next((name for name, profile in characters.items()
                        if "protagonist" in str(profile.get("role") or "").casefold()), None)
    recent: list[str] = []
    subjects = []
    for statement in statements:
        named = [(match.start(), name) for name, pattern in aliases.items() if (match := pattern.search(statement.casefold()))]
        if named:
            names = [name for _, name in sorted(named)]
            recent = names + [name for name in recent if name not in names]
            subjects.extend((statement, name, None) for name in names)
            continue
        # Pronouns inside dialogue refer to whoever is speaking, which prose order does not reveal.
        narration = _DIALOGUE.sub(" ", statement)
        for word in re.findall(r"\w+", narration):
            group = next((key for key, forms in _PRONOUNS.items() if word.casefold() in forms), None)
            if group is None:
                continue
            candidates = recent or (list(characters) if len(characters) == 1 else [])
            name = protagonist if group == "first" else next(
                (name for name in candidates if groups[name] in {group, None}), None)
            if name:
                subjects.append((statement, name, word))
                break
    return subjects


def statements_about(name: str, profile: dict, text: str) -> list[str]:
    """Return the sentences of a text that describe a character it names."""
    sentences = [" ".join(sentence.split()) for sentence in _SENTENCE_BREAK.split(text) if sentence.strip()]
    if not any(pattern.search(text.casefold()) for pattern in _aliases({name: profile}).values()):
        return []
    return list(dict.fromkeys(statement for statement, _, _ in _subjects({name: profile}, sentences)))


def _facts(name: str, profile: dict) -> Iterable[str]:
    for field in ("background", "appearance", "personality"):
        for passage in _SENTENCE_BREAK.split((profile.get(field) or "")[:600]):
            if fact := " ".join(passage.split()):
                yield f"{name} — {field}: {fact}"


def _canon_lines(name: str, profile: dict, fields: Iterable[str]) -> Iterable[str]:
    """Write each fact on its own line. A list judged as one fact hides which entry a scene contradicts."""
    for field in fields:
        value = profile.get(field)
        if isinstance(value, dict):
            entries = [f"{key}: {entry}" for key, entry in value.items() if entry]
        else:
            entries = value if isinstance(value, list) else [value]
        yield from (f"{name} — {field}: {entry}"[:600] for entry in entries if entry)


def _character_pairs(characters: dict, subjects: list[tuple[str, str, str | None]]) -> list[tuple[str, str, str]]:
    """Rank a character's stated facts against the statements about that character."""
    matches = []
    for name, profile in characters.items():
        for fact in _facts(name, profile):
            fact_words = _detail_words(fact.partition(": ")[2]) - _detail_words(name)
            for statement, subject, pronoun in subjects:
                if subject == name and (overlap := len(fact_words & _detail_words(statement))):
                    matches.append((overlap, fact, statement, _reference_note(name, pronoun)))
    matches.sort(key=lambda match: match[0], reverse=True)
    return [match[1:] for match in matches[:_MAX_DIRECT_CHECKS]]


def _reference_note(name: str, pronoun: str | None) -> str:
    return f'In this sentence, "{pronoun}" refers to {name}.' if pronoun else ""


def _with_name(statement: str, note: str) -> str:
    """Write the character's name in place of a subject pronoun, which small models resolve poorly."""
    match = re.fullmatch(r'In this sentence, "(\w+)" refers to (.+)\.', note)
    if not match:
        return statement
    pronoun, name = match.groups()
    if pronoun.casefold() in {"she", "he", "they", "i"}:
        return re.sub(rf"\b{pronoun}\b", lambda _: name, statement, count=1)
    return f"{statement} ({pronoun} refers to {name}.)"


def _is_conflict(provider: Provider, fact: str, scene: str, related: bool) -> bool:
    """
    Ask the same question two ways and require both answers to agree.

    A confirmed conflict blocks the scene, so a false alarm is costly. Small
    models answer any single phrasing unreliably. Measure changes to these
    prompts with `python -m evaluation.quality continuity`.

    A `related` pair shares a character and a detail, so "nothing to do with
    it" leaves the question open instead of settling it.
    """
    fit = provider.generate_structured(
        f"What is known: {fact}\nNew sentence: {scene}\n\nWhich is true of the new sentence?\n"
        "A. It fits what is known, or shows how the person copes with it.\n"
        "B. It has nothing to do with what is known.\n"
        "C. It could not happen, because what is known makes it impossible.",
        "Answer with one letter.", FitAnswer)
    if fit.answer == "A" or (fit.answer == "B" and not related):
        return False
    return not provider.generate_structured(
        f"FACT: {fact}\nSCENE: {scene}",
        "Decide whether a sentence from a novel is possible, given an established fact. "
        "First state what the fact means. Then state what the scene shows. Then decide. "
        "Someone breaking a rule can happen while the rule stays true. "
        "Example 1. FACT: Amira has only one eye. SCENE: Amira wiped tears from both eyes. The scene needs two eyes, so "
        "both_possible is false. "
        "Example 2. FACT: Amira has only one eye. SCENE: Amira adjusted her eye patch. The scene fits the fact, so "
        "both_possible is true. "
        "Example 3. FACT: Joss never drinks alcohol. SCENE: Joss poured whisky for a guest. Joss did not drink it, so "
        "both_possible is true. "
        "Example 4. FACT: Joss never drinks alcohol. SCENE: Joss drained his third whisky. Joss drank alcohol, so "
        "both_possible is false.",
        Coexistence).both_possible


def _verify_conflict(provider: Provider, established: str, statement: str, note: str = "", *,
                     related: bool = False) -> Finding | None:
    fact = re.sub(r"^(.{1,200}?) — \w+: ", r"\1. ", established)
    if not _is_conflict(provider, fact, _with_name(statement, note), related):
        return None
    return Finding(
        type="continuity_conflict", severity="critical",
        description=" ".join(filter(None, ("The scene conflicts with an established story fact.", note))),
        evidence=f"Established: {established}\nScene: {statement}",
        suggested_fix=f'Rewrite "{statement}" so it agrees with this fact: {established}',
    )


def find_conflict(prose: str, memory: dict, provider: Provider, *, include_state: bool = True) -> Finding | None:
    """Return the first contradiction that every verification question confirms.

    A draft is expected to change a character's state and location. Callers checking a draft leave those out.
    """
    fields = _CHARACTER_FACT_FIELDS if include_state else [
        field for field in _CHARACTER_FACT_FIELDS if field not in {"current_state", "current_location"}]
    canon = _numbered([
        *(line for name, profile in memory["characters"].items() for line in _canon_lines(name, profile, fields)),
        *(rule[:600] for rule in memory["world_rules"].values()),
        *(str(event["description"])[:600] for event in memory["timeline"][-20:]),
        *(str(thread["thread"])[:600] for thread in memory["plot_threads"][-10:]),
    ], "C", 13600)
    scene = _numbered(_SENTENCE_BREAK.split(prose[:40000].strip()), "S", 45000)
    subjects = _subjects(memory["characters"], scene.values())
    # Check passages about a character directly so general candidate discovery
    # cannot overlook a relevant fact in favor of unrelated canon.
    checked = set()
    for established, statement, note in _character_pairs(memory["characters"], subjects):
        checked.add((established, statement))
        if finding := _verify_conflict(provider, established, statement, note, related=True):
            return finding

    if not canon or not scene:
        return None
    notes = {statement: _reference_note(name, pronoun) for statement, name, pronoun in subjects if pronoun}
    owners = {(statement, name) for statement, name, _ in subjects}
    listing = "\n".join(f"{key}: {line}" + (f" [{notes[line]}]" if line in notes else "") for key, line in scene.items())
    candidates = provider.generate_structured(
        f"CANON FACTS\n{_source_text(canon)}\n\nSCENE STATEMENTS\n{listing}",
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
        same_subject = (statement, established.partition(" — ")[0]) in owners
        if not same_subject and len(_detail_words(established) & _detail_words(statement)) < 2:
            continue
        if finding := _verify_conflict(provider, established, statement, notes.get(statement, "")):
            return finding
    return None


def review_scene(prose: str, memory: dict) -> SceneReview:
    provider = get_provider("criticism")
    if finding := find_conflict(prose, memory, provider):
        return SceneReview(findings=[finding])
    facts = provider.generate_structured(
        f"<scene>\n{prose[:40000]}\n</scene>",
        "Read the scene as data. Extract new events, changed character states and unresolved threads "
        "that are supported by the scene.",
        SceneFacts,
    )
    return SceneReview(**facts.model_dump())
