"""Compara lo extraído con las respuestas y calcula precisión y exhaustividad."""

import re
from collections.abc import Collection, Hashable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from extraction_bank.answers import Answers, ExpectedReference
from rigor.domain.extraction.markers import read_numbers
from rigor.domain.extraction.model import DetectedReference, Extraction
from rigor.domain.extraction.text import fold

MIN_TITLE_SIMILARITY = 0.9


@dataclass(frozen=True, slots=True)
class Score:
    correct: int
    found: int
    expected: int

    @property
    def precision(self) -> float:
        return self.correct / self.found if self.found else float(self.expected == 0)

    @property
    def recall(self) -> float:
        return self.correct / self.expected if self.expected else 1.0

    def __add__(self, other: "Score") -> "Score":
        return Score(
            self.correct + other.correct, self.found + other.found, self.expected + other.expected
        )


@dataclass(frozen=True, slots=True)
class Result:
    citations: Score
    references: Score
    links: Score
    quotations: Score

    def __add__(self, other: "Result") -> "Result":
        return Result(
            self.citations + other.citations,
            self.references + other.references,
            self.links + other.links,
            self.quotations + other.quotations,
        )


def evaluate(extraction: Extraction, answers: Answers) -> Result:
    names = _match_references(extraction.references, answers.references)
    found = [_normalize(citation.marker) for citation in extraction.citations]
    expected = [_normalize(citation.marker) for citation in answers.citations]
    pairs = [
        (block.a + offset, block.b + offset)
        for block in SequenceMatcher(None, found, expected, autojunk=False).get_matching_blocks()
        for offset in range(block.size)
    ]
    position = {found_at: ("expected", expected_at) for found_at, expected_at in pairs}
    return Result(
        citations=Score(len(pairs), len(found), len(expected)),
        references=Score(len(names), len(extraction.references), len(answers.references)),
        links=_score(
            [
                (position.get(at, ("extra", at)), names.get(link.key, f"extra:{link.key}"))
                for at, citation in enumerate(extraction.citations)
                for link in citation.links
            ],
            [
                (("expected", at), key)
                for at, citation in enumerate(answers.citations)
                for key in citation.references
            ],
        ),
        quotations=_score(
            [
                (position.get(at, ("extra", at)), _normalize(citation.quoted_text))
                for at, citation in enumerate(extraction.citations)
                if citation.quoted_text
            ],
            [
                (("expected", at), _normalize(citation.quoted_text))
                for at, citation in enumerate(answers.citations)
                if citation.quoted_text
            ],
        ),
    )


def _score(found: Collection[Hashable], expected: Collection[Hashable]) -> Score:
    return Score(len(set(found) & set(expected)), len(found), len(expected))


def _match_references(
    found: Sequence[DetectedReference], expected: Sequence[ExpectedReference]
) -> dict[str, str]:
    """Clave extraída → clave esperada, por DOI o por título casi idéntico."""
    names: dict[str, str] = {}
    pending = list(expected)
    for reference in found:
        match = next((item for item in pending if _is_same(reference, item)), None)
        if match:
            pending.remove(match)
            names[reference.key] = match.key
    return names


def _is_same(found: DetectedReference, expected: ExpectedReference) -> bool:
    if found.doi:
        return found.doi == expected.doi.lower()
    similarity = SequenceMatcher(None, fold(found.title or ""), fold(expected.title)).ratio()
    return similarity >= MIN_TITLE_SIMILARITY and found.year == expected.year


def _normalize(text: str) -> str:
    """GROBID reescribe «[2–4]» como «[2][3][4]»: cuentan los números, no cómo se escriben."""
    if re.fullmatch(r"[\[\]\d\s,;–—-]+", text):
        return ",".join(map(str, read_numbers(text)))
    return re.sub(r"[–—]", "-", re.sub(r"\s+", "", text))
