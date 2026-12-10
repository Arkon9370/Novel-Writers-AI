"""Find exact phrase overlap and repeated passages for review."""
from collections import Counter
import re

from models.novel import Finding, ResearchItem

_WORDS = re.compile(r"[^\W_]+(?:['’][^\W_]+)?", re.UNICODE)


def _phrases(text: str, length: int) -> list[tuple[str, ...]]:
    words = _WORDS.findall(text.casefold())
    return [tuple(words[index:index + length]) for index in range(len(words) - length + 1)]


def originality_findings(prose: str, research: list[ResearchItem], length: int) -> list[Finding]:
    phrases = _phrases(prose, length)
    counts = Counter(phrases)
    findings = []
    for source in research:
        matches = next((phrase for phrase in _phrases(source.claim, length) if phrase in counts), None)
        if matches:
            findings.append(Finding(type="reference_overlap", severity="high",
                                    description=f"An exact phrase overlaps with {source.source}.",
                                    evidence=" ".join(matches),
                                    suggested_fix="Rewrite the passage in original language."))
    repeated = next((phrase for phrase, count in counts.items() if count > 1), None)
    if repeated:
        findings.append(Finding(type="repeated_passage", severity="medium", evidence=" ".join(repeated),
                                description="A phrase repeats within the scene.",
                                suggested_fix="Check whether the repetition serves the scene."))
    return findings
