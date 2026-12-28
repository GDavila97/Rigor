from dataclasses import replace
from uuid import UUID, uuid4

from rigor.domain.bibliography import Reference, ReferenceDataSource
from rigor.domain.citations import Citation, CitationReference, CitationStyle
from rigor.domain.extraction.merging import (
    ExtractionChanges,
    StoredExtraction,
    merge,
    unique_key,
)
from rigor.domain.extraction.model import (
    DetectedCitation,
    DetectedLink,
    DetectedReference,
    Extraction,
)
from rigor.domain.values import RecordOrigin, TextSpan
from support.factories import NOW

VERSION = uuid4()


def reference(key: str, **values: object) -> DetectedReference:
    fields: dict[str, object] = {"original_text": f"Entrada {key}", "title": f"Título {key}"}
    return replace(DetectedReference(key=key), **{**fields, **values})  # type: ignore[arg-type]


def citation(
    start: int, *keys: str, marker: str = "", missing: tuple[str, ...] = (), sentence: str = ""
) -> DetectedCitation:
    marker = marker or f"[{', '.join(keys)}]"
    return DetectedCitation(
        paragraph=1,
        page=1,
        span=TextSpan(start, start + len(marker)),
        sentence=sentence or f"Frase {start}",
        marker=marker,
        style=CitationStyle.NUMERIC,
        links=tuple(DetectedLink(key, 0.95) for key in keys),
        missing_keys=missing,
    )


def extraction(
    references: list[DetectedReference], citations: list[DetectedCitation]
) -> Extraction:
    return Extraction(
        paragraphs=(),
        citations=tuple(citations),
        references=tuple(references),
        warnings=frozenset(),
    )


def apply(stored: StoredExtraction, changes: ExtractionChanges) -> StoredExtraction:
    """Lo mismo que hace el trabajo de extracción sobre la base."""
    references = {item.id: item for item in stored.references}
    citations = {item.id: item for item in stored.citations}
    for removed in changes.removed_references:
        del references[removed]
    for removed in changes.removed_citations:
        del citations[removed]
    references |= {i.id: i for i in (*changes.updated_references, *changes.added_references)}
    citations |= {i.id: i for i in (*changes.updated_citations, *changes.added_citations)}
    cleared = {*changes.relinked_citations, *changes.removed_citations}
    links = [link for link in stored.links if link.citation_id not in cleared]
    return StoredExtraction(
        references=sorted(references.values(), key=lambda item: item.position),
        citations=sorted(citations.values(), key=lambda item: item.span.start),
        links=[*links, *changes.links],
    )


def first_extraction(found: Extraction) -> StoredExtraction:
    empty = StoredExtraction()
    return apply(empty, merge(VERSION, empty, found))


def repeat(stored: StoredExtraction, found: Extraction) -> StoredExtraction:
    result = apply(stored, merge(VERSION, stored, found))
    keys = [item.key for item in result.references]
    assert len(set(keys)) == len(keys)
    assert {link.reference_id for link in result.links} <= {item.id for item in result.references}
    return result


def with_reference(stored: StoredExtraction, changed: Reference) -> StoredExtraction:
    others = [item for item in stored.references if item.id != changed.id]
    return replace(stored, references=[*others, changed])


def with_citation(stored: StoredExtraction, changed: Citation) -> StoredExtraction:
    others = [item for item in stored.citations if item.id != changed.id]
    return replace(stored, citations=[*others, changed])


def links_of(stored: StoredExtraction, citation_id: UUID) -> list[str]:
    keys = {item.id: item.key for item in stored.references}
    return [keys[link.reference_id] for link in stored.links if link.citation_id == citation_id]


ORIGINAL = extraction(
    [reference("1"), reference("2"), reference("3")], [citation(0, "1"), citation(50, "2", "3")]
)


def test_repeating_the_same_extraction_changes_nothing() -> None:
    stored = first_extraction(ORIGINAL)

    assert repeat(stored, ORIGINAL) == stored
    assert [item.position for item in stored.references] == [1, 2, 3]


def test_what_nobody_touched_follows_the_new_extraction() -> None:
    stored = first_extraction(ORIGINAL)
    improved = extraction(
        [reference("1", year=2020), reference("3")],
        [citation(0, "3", marker="[1]"), citation(80, "1")],
    )

    result = repeat(stored, improved)

    assert [item.key for item in result.references] == ["1", "3"]
    assert result.references[0].year == 2020
    assert result.references[0].id == stored.references[0].id
    assert len(result.citations) == 2
    assert links_of(result, stored.citations[0].id) == ["3"]


def test_entries_that_change_number_keep_their_identity() -> None:
    stored = first_extraction(ORIGINAL)
    swapped = extraction(
        [
            reference("1", original_text="Entrada 2"),
            reference("2", original_text="Entrada 1"),
            reference("3"),
        ],
        [],
    )

    result = repeat(stored, swapped)

    assert result.references[0].id == stored.references[1].id
    assert result.references[1].id == stored.references[0].id


def test_a_corrected_reference_keeps_its_data() -> None:
    stored = first_extraction(ORIGINAL)
    corrected = replace(stored.references[1], title="Título corregido", corrected_at=NOW)
    stored = with_reference(stored, corrected)

    result = repeat(stored, ORIGINAL)

    assert result.references[1] == corrected
    assert links_of(result, stored.citations[0].id) == ["1"]
    assert links_of(result, stored.citations[1].id) == ["2", "3"]


def test_a_corrected_reference_is_not_confused_with_another_of_the_same_number() -> None:
    stored = first_extraction(ORIGINAL)
    corrected = replace(stored.references[1], title="Título corregido", corrected_at=NOW)
    stored = with_reference(stored, corrected)
    renumbered = extraction([reference("2", original_text="Otra", title="Otra")], [])

    result = repeat(stored, renumbered)

    assert [item.key for item in result.references] == ["2-2", "2"]
    assert result.references[1] == corrected


def test_an_added_reference_stays_and_absorbs_its_detection() -> None:
    stored = first_extraction(ORIGINAL)
    added = Reference(
        document_version_id=VERSION,
        position=4,
        key="moreno2021",
        title="Un Estudio",
        year=2021,
        doi="10.1000/abc",
        data_source=ReferenceDataSource.USER,
        type=stored.references[0].type,
    )
    stored = with_reference(stored, added)

    unseen = repeat(stored, ORIGINAL)
    by_doi = repeat(stored, extraction([reference("9", doi="10.1000/abc")], [citation(0, "9")]))
    by_title = repeat(stored, extraction([reference("9", title="un estudio", year=2021)], []))

    assert unseen.references[-1] == added
    assert by_doi.references == [replace(added, position=1)]
    assert links_of(by_doi, by_doi.citations[0].id) == ["moreno2021"]
    assert by_title.references == [replace(added, position=1)]


def test_a_dismissed_detection_does_not_come_back() -> None:
    stored = first_extraction(ORIGINAL)
    stored = with_citation(stored, replace(stored.citations[0], dismissed_at=NOW))
    stored = with_reference(stored, replace(stored.references[2], dismissed_at=NOW))

    result = repeat(stored, ORIGINAL)

    assert result.citations[0].dismissed_at == NOW
    assert result.references[2].dismissed_at == NOW
    assert len(result.citations) == 2


def test_the_links_of_a_corrected_citation_do_not_change() -> None:
    stored = first_extraction(ORIGINAL)
    first = replace(stored.citations[0], missing_keys=("7",), corrected_at=NOW)
    manual = CitationReference(
        citation_id=first.id,
        reference_id=stored.references[1].id,
        position=1,
        origin=RecordOrigin.USER,
    )
    kept = [link for link in stored.links if link.citation_id != first.id]
    stored = replace(with_citation(stored, first), links=[*kept, manual])
    # La cita se mueve, y la referencia enlazada a mano deja de detectarse.
    moved = extraction(
        [reference("1"), reference("3")],
        [citation(20, "1", missing=("8",), sentence=first.sentence)],
    )

    result = repeat(stored, moved)

    [found] = result.citations
    assert (found.id, found.span.start, found.missing_keys) == (first.id, 20, ("7",))
    assert links_of(result, first.id) == ["2"]
    assert [item.key for item in result.references] == ["1", "3", "2"]


def test_a_corrected_citation_that_is_no_longer_detected_is_kept() -> None:
    stored = first_extraction(ORIGINAL)
    corrected = replace(stored.citations[1], corrected_at=NOW)
    stored = with_citation(stored, corrected)

    result = repeat(stored, extraction([], []))

    assert result.citations == [corrected]
    assert links_of(result, corrected.id) == ["2", "3"]


def test_a_longer_marker_at_the_same_place_is_the_same_citation() -> None:
    stored = first_extraction(ORIGINAL)
    corrected = replace(stored.citations[0], corrected_at=NOW)
    stored = with_citation(stored, corrected)

    result = repeat(stored, extraction([reference("1")], [citation(0, "1", marker="[1, 5]")]))

    assert result.citations[0].id == corrected.id
    assert result.citations[0].marker == "[1, 5]"


def test_equal_markers_in_equal_sentences_are_paired_in_order() -> None:
    twice = extraction(
        [reference("1")], [citation(0, "1", sentence="Igual"), citation(30, "1", sentence="Igual")]
    )
    stored = first_extraction(twice)

    result = repeat(
        stored,
        extraction(
            [reference("1")],
            [citation(5, "1", sentence="Igual"), citation(35, "1", sentence="Igual")],
        ),
    )

    assert [item.id for item in result.citations] == [item.id for item in stored.citations]


def test_unique_keys() -> None:
    assert unique_key("a", set()) == "a"
    assert unique_key("a", {"a", "a-2"}) == "a-3"
