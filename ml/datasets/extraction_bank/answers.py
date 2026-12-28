"""Respuestas esperadas: lo que una extracción perfecta obtendría de cada variante."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from extraction_bank.description import Cite, Description, Note, Quote, Segment

type MarkerWriter = Callable[[Cite], str]


@dataclass(frozen=True, slots=True)
class ExpectedCitation:
    marker: str
    references: tuple[str, ...]
    unlisted: tuple[str, ...]
    quoted_text: str | None
    cited_page: str | None


@dataclass(frozen=True, slots=True)
class ExpectedReference:
    key: str
    title: str
    doi: str
    year: int


@dataclass(frozen=True, slots=True)
class Answers:
    citations: tuple[ExpectedCitation, ...]
    references: tuple[ExpectedReference, ...]


def build_answers(description: Description, write_marker: MarkerWriter) -> Answers:
    body: list[ExpectedCitation] = []
    notes: list[ExpectedCitation] = []
    for section in description.sections:
        for paragraph in section.paragraphs:
            _collect(paragraph, description, write_marker, body, notes)
    return Answers(
        citations=(*body, *notes),
        references=tuple(
            ExpectedReference(work.key, work.text("title"), work.text("DOI"), work.year)
            for work in description.listed
        ),
    )


def _collect(
    segments: Sequence[Segment],
    description: Description,
    write_marker: MarkerWriter,
    found: list[ExpectedCitation],
    notes: list[ExpectedCitation],
) -> None:
    quotes = {
        _cite_of(segments, position, quote.key): quote.content
        for position, quote in enumerate(segments)
        if isinstance(quote, Quote)
    }
    for position, segment in enumerate(segments):
        if isinstance(segment, Note):
            _collect(segment.segments, description, write_marker, notes, notes)
        elif isinstance(segment, Cite):
            listed = {key: description.work(key).is_listed for key in segment.keys}
            found.append(
                ExpectedCitation(
                    marker=write_marker(segment),
                    references=tuple(key for key in segment.keys if listed[key]),
                    unlisted=tuple(key for key in segment.keys if not listed[key]),
                    quoted_text=quotes.get(position),
                    cited_page=segment.page,
                )
            )


def _cite_of(segments: Sequence[Segment], quote: int, key: str) -> int | None:
    """La cita de esa obra que sigue al fragmento o, si no hay, la última que lo precede."""
    positions = [
        position
        for position, segment in enumerate(segments)
        if isinstance(segment, Cite) and key in segment.keys
    ]
    after = [position for position in positions if position > quote]
    return after[0] if after else max(positions, default=None)
