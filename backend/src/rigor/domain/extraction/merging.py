"""Compara una extracción con lo guardado y respeta lo que corrigió el usuario."""

from collections import defaultdict, deque
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, replace
from uuid import UUID, uuid4

from rigor.domain.bibliography import Reference
from rigor.domain.citations import Citation, CitationReference
from rigor.domain.extraction.model import DetectedCitation, DetectedReference, Extraction
from rigor.domain.extraction.text import fold

# Muy por encima de una tesis larga: más que eso es un archivo hecho para agotar el servidor.
MAX_CITATIONS = 10_000
MAX_REFERENCES = 5_000
# Detectar citas cuesta más cuanto mayor es el párrafo; este equivale a unas 40 páginas.
MAX_PARAGRAPH_LENGTH = 100_000

type Rule[Stored, Found] = tuple[
    Callable[[Stored], Hashable | None], Callable[[Found], Hashable | None]
]


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredExtraction:
    references: Sequence[Reference] = ()
    citations: Sequence[Citation] = ()
    links: Sequence[CitationReference] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class ExtractionChanges:
    added_references: tuple[Reference, ...]
    updated_references: tuple[Reference, ...]
    removed_references: tuple[UUID, ...]
    added_citations: tuple[Citation, ...]
    updated_citations: tuple[Citation, ...]
    removed_citations: tuple[UUID, ...]
    # Citas guardadas cuyos enlaces se cambian por los de `links`.
    relinked_citations: tuple[UUID, ...]
    links: tuple[CitationReference, ...]


REFERENCE_RULES: tuple[Rule[Reference, DetectedReference], ...] = (
    (lambda old: (old.key, old.original_text), lambda new: (new.key, new.original_text)),
    (lambda old: old.original_text, lambda new: new.original_text),
    (lambda old: old.doi, lambda new: new.doi),
    (
        lambda old: (fold(old.title), old.year) if old.title else None,
        lambda new: (fold(new.title), new.year) if new.title else None,
    ),
    # Una clave como «3» puede pasar a otra obra: no basta para dar por corregida la nueva.
    (lambda old: None if old.is_from_user else old.key, lambda new: new.key),
)
CITATION_RULES: tuple[Rule[Citation, DetectedCitation], ...] = (
    (lambda old: (old.span.start, old.marker), lambda new: (new.span.start, new.marker)),
    (lambda old: (old.marker, old.sentence), lambda new: (new.marker, new.sentence)),
    (lambda old: (old.span.start, old.sentence), lambda new: (new.span.start, new.sentence)),
)


def merge(version_id: UUID, stored: StoredExtraction, found: Extraction) -> ExtractionChanges:
    citation_pairs = _pair(stored.citations, found.citations, CITATION_RULES)
    paired_citations = {citation.id for citation in citation_pairs.values()}
    kept_citations = {citation.id for citation in stored.citations if citation.is_from_user}
    references = _merge_references(
        version_id, stored, found.references, cited_by_user=kept_citations
    )

    added: list[Citation] = []
    updated: list[Citation] = []
    relinked: list[UUID] = []
    links: list[CitationReference] = []
    for number, detected in enumerate(found.citations):
        current = citation_pairs.get(number)
        citation = _build_citation(version_id, current, detected)
        (updated if current else added).append(citation)
        if current and current.is_from_user:
            continue
        if current:
            relinked.append(citation.id)
        links.extend(_build_links(citation, detected, references.ids_by_key))
    return ExtractionChanges(
        added_references=tuple(references.added),
        updated_references=tuple(references.updated),
        removed_references=tuple(references.removed),
        added_citations=tuple(added),
        updated_citations=tuple(updated),
        removed_citations=tuple(
            citation.id
            for citation in stored.citations
            if citation.id not in paired_citations | kept_citations
        ),
        relinked_citations=tuple(relinked),
        links=tuple(links),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _MergedReferences:
    added: list[Reference]
    updated: list[Reference]
    removed: list[UUID]
    ids_by_key: dict[str, UUID]


def _merge_references(
    version_id: UUID,
    stored: StoredExtraction,
    found: Sequence[DetectedReference],
    *,
    cited_by_user: set[UUID],
) -> _MergedReferences:
    pairs = _pair(stored.references, found, REFERENCE_RULES)
    paired = {reference.id for reference in pairs.values()}
    needed = {link.reference_id for link in stored.links if link.citation_id in cited_by_user}
    unpaired = [reference for reference in stored.references if reference.id not in paired]
    kept = [reference for reference in unpaired if reference.is_from_user or reference.id in needed]
    fixed = [reference for reference in pairs.values() if reference.is_from_user]
    keys = {reference.key for reference in (*kept, *fixed)}

    result = _MergedReferences(
        added=[],
        updated=[],
        removed=[item.id for item in unpaired if item not in kept],
        ids_by_key={},
    )
    for number, detected in enumerate(found):
        current = pairs.get(number)
        if current and current.is_from_user:
            reference = replace(current, position=number + 1)
        else:
            key = unique_key(detected.key, keys)
            keys.add(key)
            reference = _build_reference(version_id, current, detected, key, number + 1)
        (result.updated if current else result.added).append(reference)
        result.ids_by_key[detected.key] = reference.id
    result.updated.extend(
        replace(reference, position=position)
        for position, reference in enumerate(kept, start=len(found) + 1)
    )
    return result


def unique_key(key: str, taken: set[str]) -> str:
    candidate, number = key, 1
    while candidate in taken:
        number += 1
        candidate = f"{key}-{number}"
    return candidate


def _pair[Stored, Found](
    stored: Sequence[Stored], found: Sequence[Found], rules: Sequence[Rule[Stored, Found]]
) -> dict[int, Stored]:
    """Lo guardado que corresponde a cada posición de `found`. Cada elemento se usa una vez."""
    pairs: dict[int, Stored] = {}
    free = dict(enumerate(stored))
    for key_of_stored, key_of_found in rules:
        available: defaultdict[Hashable, deque[int]] = defaultdict(deque)
        for position, old in free.items():
            if (key := key_of_stored(old)) is not None:
                available[key].append(position)
        for number, new in enumerate(found):
            options = None if number in pairs else available.get(key_of_found(new))
            if options:
                pairs[number] = free.pop(options.popleft())
    return pairs


def _build_reference(
    version_id: UUID, current: Reference | None, found: DetectedReference, key: str, position: int
) -> Reference:
    return Reference(
        id=current.id if current else uuid4(),
        document_version_id=version_id,
        position=position,
        key=key,
        original_text=found.original_text,
        data_source=found.data_source,
        title=found.title,
        authors=found.authors,
        year=found.year,
        venue=found.venue,
        volume=found.volume,
        pages=found.pages,
        doi=found.doi,
        isbn=found.isbn,
        url=found.url,
        abstract=found.abstract,
        type=found.type,
    )


def _build_citation(
    version_id: UUID, current: Citation | None, found: DetectedCitation
) -> Citation:
    detected = Citation(
        document_version_id=version_id,
        page=found.page,
        paragraph=found.paragraph,
        span=found.span,
        sentence=found.sentence,
        marker=found.marker,
        style=found.style,
        quoted_text=found.quoted_text,
        cited_page=found.cited_page,
        missing_keys=found.missing_keys,
    )
    if current is None:
        return detected
    return replace(
        detected,
        id=current.id,
        missing_keys=current.missing_keys if current.is_from_user else found.missing_keys,
        corrected_at=current.corrected_at,
        dismissed_at=current.dismissed_at,
    )


def _build_links(
    citation: Citation, found: DetectedCitation, reference_ids: dict[str, UUID]
) -> list[CitationReference]:
    return [
        CitationReference(
            citation_id=citation.id,
            reference_id=reference_ids[link.key],
            position=position,
            confidence=link.confidence,
        )
        for position, link in enumerate(found.links, start=1)
    ]
