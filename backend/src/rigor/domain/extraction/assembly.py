"""Convierte lo que leyó un lector en citas con su frase, enlazadas con la bibliografía."""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from rigor.domain.citations import CitationStyle
from rigor.domain.extraction.entries import (
    has_labels,
    is_bibliography_heading,
    read_entries,
)
from rigor.domain.extraction.linking import (
    CERTAIN,
    EXACT,
    PROBABLE,
    ReferenceIndex,
    reference_name,
)
from rigor.domain.extraction.markers import (
    Marker,
    find_author_year,
    find_bracketed_numbers,
    find_cited_page,
    find_parenthesised_numbers,
    find_superscripts,
)
from rigor.domain.extraction.model import (
    CitationHint,
    DetectedCitation,
    DetectedLink,
    DetectedReference,
    Extraction,
    Paragraph,
    ParagraphKind,
    RawDocument,
    RawParagraph,
)
from rigor.domain.extraction.sentences import find_quotation, split_sentences
from rigor.domain.extraction.text import fold
from rigor.domain.projects import DocumentFormat, ExtractionWarning
from rigor.domain.values import TextSpan

CITING_KINDS = frozenset({ParagraphKind.BODY, ParagraphKind.TABLE, ParagraphKind.FOOTNOTE})
MIN_NOTE_WORDS = 4
MIN_TITLE_LENGTH = 12

type MarkerFinder = Callable[[RawParagraph], list[Marker]]


def _find_author_year(paragraph: RawParagraph) -> list[Marker]:
    return find_author_year(paragraph.text)


def _find_numeric(paragraph: RawParagraph) -> list[Marker]:
    return find_bracketed_numbers(paragraph.text)


def _find_superscripts(paragraph: RawParagraph) -> list[Marker]:
    return find_superscripts(paragraph.text, paragraph.superscripts)


FINDERS: dict[CitationStyle, MarkerFinder] = {
    CitationStyle.AUTHOR_YEAR: _find_author_year,
    CitationStyle.NUMERIC: _find_numeric,
    CitationStyle.SUPERSCRIPT: _find_superscripts,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class _Mention:
    """Una cita dentro de su párrafo, ya enlazada."""

    span: TextSpan
    style: CitationStyle
    page: int | None
    cited_page: str | None
    links: tuple[DetectedLink, ...]
    missing_keys: tuple[str, ...]


def assemble(raw: RawDocument) -> Extraction:
    paragraphs = _mark_bibliography(raw.paragraphs)
    listed = [item for item in paragraphs if item.kind is ParagraphKind.REFERENCE]
    entries = [item.text for item in listed]
    references = list(raw.references)
    warnings = set(raw.warnings)
    if raw.format is DocumentFormat.DOCX:
        references = _merge(references, read_entries(entries))
    if not references:
        warnings.add(ExtractionWarning.BIBLIOGRAPHY_NOT_FOUND)
    index = ReferenceIndex(references)
    # Word no escribe en el texto los números de una lista automática.
    numbered = has_labels(entries) or sum(item.is_list_item for item in listed) * 2 > len(listed)
    # Con `\cite` en el documento, un año entre paréntesis casi nunca es otra cita.
    only_certain = raw.format is DocumentFormat.LATEX and any(item.hints for item in paragraphs)
    find_markers = _choose_finder(paragraphs, index, numbered=numbered)
    mentions = [
        _find_mentions(paragraph, raw.format, find_markers, index, only_certain=only_certain)
        for paragraph in paragraphs
    ]
    extraction = Extraction(
        paragraphs=_place(paragraphs),
        citations=(),
        references=tuple(references),
        warnings=frozenset(warnings),
    )
    extraction = replace(
        extraction, citations=tuple(_build_citations(paragraphs, mentions, extraction.paragraphs))
    )
    if raw.format is DocumentFormat.LATEX:
        return extraction
    return _name_references(extraction, numbered=find_markers is not _find_author_year)


def _mark_bibliography(paragraphs: Sequence[RawParagraph]) -> list[RawParagraph]:
    """La bibliografía empieza en su título y acaba en el siguiente. Cuenta el último título."""
    result = list(paragraphs)
    if any(item.kind is ParagraphKind.REFERENCE for item in result):
        return result
    headings = [
        position
        for position, item in enumerate(result)
        if item.kind in {ParagraphKind.BODY, ParagraphKind.HEADING}
        and is_bibliography_heading(item.text)
    ]
    if not headings:
        return result
    start = headings[-1]
    result[start] = replace(result[start], kind=ParagraphKind.HEADING)
    for position in range(start + 1, len(result)):
        if result[position].kind is ParagraphKind.HEADING:
            break
        if result[position].kind is ParagraphKind.BODY:
            result[position] = replace(result[position], kind=ParagraphKind.REFERENCE)
    return result


def _merge(
    embedded: Sequence[DetectedReference], listed: Sequence[DetectedReference]
) -> list[DetectedReference]:
    """Los datos incrustados son exactos; la lista aporta el texto, el número y lo que falte."""
    pending = list(listed)
    merged = []
    for reference in embedded:
        entry = next((item for item in pending if _is_same_work(reference, item)), None)
        if entry is None:
            merged.append(reference)
            continue
        pending.remove(entry)
        merged.append(
            replace(
                reference,
                original_text=entry.original_text,
                number=entry.number,
                year_suffix=entry.year_suffix,
            )
        )
    merged.extend(replace(item, key=f"listed-{item.key}") for item in pending)
    last = len(listed) + 1
    return sorted(merged, key=lambda item: item.number or last)


def _is_same_work(embedded: DetectedReference, listed: DetectedReference) -> bool:
    if embedded.doi and listed.doi:
        return embedded.doi == listed.doi
    title = fold(embedded.title or "")
    return len(title) >= MIN_TITLE_LENGTH and title in fold(listed.original_text or "")


def _choose_finder(
    paragraphs: Sequence[RawParagraph], index: ReferenceIndex, *, numbered: bool
) -> MarkerFinder:
    """El estilo es uno para todo el documento: evita confundir «[0, 1]» o «(2)» con citas."""
    citing = [item for item in paragraphs if item.kind in CITING_KINDS]

    def count(finder: MarkerFinder) -> int:
        return sum(_is_plausible(marker, index) for item in citing for marker in finder(item))

    counts = Counter({style: count(finder) for style, finder in FINDERS.items()})
    # Con la lista numerada, unas pocas menciones como «Moreno (2021) [3]» no cambian el estilo.
    if numbered and (counts[CitationStyle.NUMERIC] or counts[CitationStyle.SUPERSCRIPT]):
        counts[CitationStyle.AUTHOR_YEAR] = 0
    style, total = counts.most_common(1)[0]
    if total == 0 and numbered:
        return lambda paragraph: [
            marker
            for marker in find_parenthesised_numbers(paragraph.text)
            if _is_plausible(marker, index)
        ]
    return FINDERS[style]


def _is_plausible(marker: Marker, index: ReferenceIndex) -> bool:
    return marker.style is CitationStyle.AUTHOR_YEAR or any(
        index.link(work) for work in marker.works
    )


def _find_mentions(
    paragraph: RawParagraph,
    document_format: DocumentFormat,
    find_markers: MarkerFinder,
    index: ReferenceIndex,
    *,
    only_certain: bool,
) -> list[_Mention]:
    if paragraph.kind not in CITING_KINDS:
        return []
    exact = [hint for hint in paragraph.hints if hint.is_exact]
    suggested = _join_hints(paragraph.text, [hint for hint in paragraph.hints if not hint.is_exact])
    mentions = [_from_exact(hint, paragraph, document_format, index) for hint in exact]
    for marker in find_markers(paragraph):
        if _overlapping(marker.span, [hint.span for hint in exact]):
            continue
        support = _overlapping(marker.span, [hint.span for hint in suggested])
        mention = _from_marker(marker, paragraph, index, [suggested[item] for item in support])
        if only_certain and not any(link.confidence >= CERTAIN for link in mention.links):
            continue
        mentions.append(mention)
    taken = [mention.span for mention in mentions]
    mentions.extend(
        _from_suggestion(hint, paragraph)
        for hint in suggested
        if hint.keys and not _overlapping(hint.span, taken)
    )
    return sorted(mentions, key=lambda mention: mention.span.start)


def _from_exact(
    hint: CitationHint,
    paragraph: RawParagraph,
    document_format: DocumentFormat,
    index: ReferenceIndex,
) -> _Mention:
    known = [key for key in hint.keys if index.has_key(key)]
    marker = paragraph.text[hint.span.start : hint.span.end]
    return _Mention(
        span=hint.span,
        style=CitationStyle.LATEX
        if document_format is DocumentFormat.LATEX
        else _style_of(marker, hint.span, paragraph),
        page=paragraph.page,
        cited_page=hint.cited_page or find_cited_page(marker),
        links=tuple(DetectedLink(key, EXACT) for key in known),
        missing_keys=tuple(key for key in hint.keys if key not in known),
    )


def _from_marker(
    marker: Marker,
    paragraph: RawParagraph,
    index: ReferenceIndex,
    support: Sequence[CitationHint],
) -> _Mention:
    """`support` es lo que propuso el lector del PDF: confirma un enlace o cubre uno que falta."""
    links: dict[str, DetectedLink] = {}
    missing = []
    for work in marker.works:
        link = index.link(work)
        if link is None:
            missing.append(work.label)
        else:
            links.setdefault(link.key, link)
    suggested = [key for hint in support for key in hint.keys if key not in links]
    span = marker.span
    if marker.style is CitationStyle.NUMERIC:
        # GROBID escribe «[1, 3–5, 8]» como «[1,[3][4][5]8]»: la marca es todo el conjunto.
        spans = [marker.span, *(hint.span for hint in support)]
        span = TextSpan(min(item.start for item in spans), max(item.end for item in spans))
        links |= {key: DetectedLink(key, PROBABLE) for key in suggested}
    elif len(missing) == len(suggested) == 1:
        links[suggested[0]] = DetectedLink(suggested[0], PROBABLE)
        missing = []
    is_note = paragraph.kind is ParagraphKind.FOOTNOTE
    return _Mention(
        span=span,
        style=CitationStyle.FOOTNOTE if is_note else marker.style,
        page=next((hint.page for hint in support if hint.page), paragraph.page),
        cited_page=marker.cited_page,
        links=tuple(links.values()),
        missing_keys=tuple(missing),
    )


def _from_suggestion(hint: CitationHint, paragraph: RawParagraph) -> _Mention:
    marker = paragraph.text[hint.span.start : hint.span.end]
    return _Mention(
        span=hint.span,
        style=_style_of(marker, hint.span, paragraph),
        page=hint.page or paragraph.page,
        cited_page=hint.cited_page or find_cited_page(marker),
        links=tuple(DetectedLink(key, PROBABLE) for key in hint.keys),
        missing_keys=(),
    )


def _style_of(marker: str, span: TextSpan, paragraph: RawParagraph) -> CitationStyle:
    if paragraph.kind is ParagraphKind.FOOTNOTE:
        return CitationStyle.FOOTNOTE
    if marker[0].isdigit() or _overlapping(span, paragraph.superscripts):
        return CitationStyle.SUPERSCRIPT
    if marker.lstrip("([ ")[:1].isdigit() and not find_author_year(f"Autor {marker}"):
        return CitationStyle.NUMERIC
    return CitationStyle.AUTHOR_YEAR


def _join_hints(text: str, hints: Sequence[CitationHint]) -> list[CitationHint]:
    """GROBID parte «[1, 3]» en dos citas: se unen si solo las separa puntuación."""
    joined: list[CitationHint] = []
    for hint in hints:
        previous = joined[-1] if joined else None
        if previous is None or text[previous.span.end : hint.span.start].strip(" ,;–-&"):
            joined.append(hint)
            continue
        joined[-1] = replace(
            previous,
            span=TextSpan(previous.span.start, hint.span.end),
            keys=tuple(dict.fromkeys((*previous.keys, *hint.keys))),
        )
    return joined


def _overlapping(span: TextSpan, others: Iterable[TextSpan]) -> list[int]:
    return [
        position
        for position, other in enumerate(others)
        if other.start < span.end and span.start < other.end
    ]


def _place(paragraphs: Sequence[RawParagraph]) -> tuple[Paragraph, ...]:
    placed = []
    start = 0
    for item in paragraphs:
        placed.append(Paragraph(text=item.text, kind=item.kind, page=item.page, start=start))
        start += len(item.text) + 1
    return tuple(placed)


def _build_citations(
    paragraphs: Sequence[RawParagraph],
    mentions: Sequence[Sequence[_Mention]],
    placed: Sequence[Paragraph],
) -> Iterable[DetectedCitation]:
    sentences = [
        split_sentences(paragraph.text, [mention.span for mention in found])
        for paragraph, found in zip(paragraphs, mentions, strict=True)
    ]

    def sentence_at(paragraph: int, position: int) -> TextSpan:
        found = [span for span in sentences[paragraph] if span.start <= position]
        return found[-1]

    for number, (paragraph, found) in enumerate(zip(paragraphs, mentions, strict=True)):
        spans = [mention.span for mention in found]
        for mention in found:
            context, sentence = paragraph, sentence_at(number, mention.span.start)
            quoted_text = find_quotation(
                context.text,
                sentence,
                mention.span,
                spans,
                has_page=mention.cited_page is not None,
            )
            if paragraph.anchor and _only_cites(paragraph.text, spans):
                context = paragraphs[paragraph.anchor.paragraph]
                sentence = sentence_at(
                    paragraph.anchor.paragraph, max(0, paragraph.anchor.offset - 1)
                )
            start = placed[number].start
            yield DetectedCitation(
                paragraph=number + 1,
                page=mention.page,
                span=TextSpan(start + mention.span.start, start + mention.span.end),
                sentence=context.text[sentence.start : sentence.end],
                marker=paragraph.text[mention.span.start : mention.span.end],
                style=mention.style,
                quoted_text=quoted_text,
                cited_page=mention.cited_page,
                links=mention.links,
                missing_keys=mention.missing_keys,
            )


def _only_cites(note: str, markers: Sequence[TextSpan]) -> bool:
    """Una nota que solo cita respalda la frase del texto desde la que se llama."""
    rest = note
    for span in reversed(markers):
        rest = rest[: span.start] + rest[span.end :]
    return len(fold(rest).split()) < MIN_NOTE_WORDS


def _name_references(extraction: Extraction, *, numbered: bool) -> Extraction:
    """Cambia las claves internas del lector por unas legibles: «3» o «moreno2021a»."""
    names: dict[str, str] = {}
    used: Counter[str] = Counter()
    for position, reference in enumerate(extraction.references, start=1):
        if numbered:
            name = str(reference.number or position)
        else:
            name = reference_name(reference.authors, reference.year, reference.year_suffix)
        used[name] += 1
        names[reference.key] = name if used[name] == 1 else f"{name}-{used[name]}"
    return replace(
        extraction,
        references=tuple(
            replace(reference, key=names[reference.key]) for reference in extraction.references
        ),
        citations=tuple(
            replace(
                citation,
                links=tuple(replace(link, key=names[link.key]) for link in citation.links),
            )
            for citation in extraction.citations
        ),
    )
