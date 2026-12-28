"""Lee el TEI XML que devuelve GROBID."""

import re
from collections.abc import Iterator, Mapping
from dataclasses import replace
from xml.etree.ElementTree import Element

from rigor.adapters.documents.xml import parse_xml
from rigor.domain.bibliography import ReferenceType
from rigor.domain.extraction.entries import find_doi, read_entries
from rigor.domain.extraction.markers import read_numbers
from rigor.domain.extraction.model import (
    Anchor,
    CitationHint,
    DetectedReference,
    ParagraphKind,
    RawDocument,
    RawParagraph,
)
from rigor.domain.extraction.text import TextBuffer, clean
from rigor.domain.projects import DocumentFormat
from rigor.domain.values import TextSpan
from rigor.ports.extractor import ExtractionError, ExtractionFailure

TEI = "{http://www.tei-c.org/ns/1.0}"
IDENTIFIER = "{http://www.w3.org/XML/1998/namespace}id"
LOST_SUPERSCRIPT = re.compile(
    r"(?:(?<=[^\W\d_]{4})|(?<=[»”)])|(?<=[^\W\d_][.,;]))(?P<gap> )?"
    r"(?P<numbers>\d{1,3}(?:\s?[,–-]\s?\d{1,3})*)(?(gap)(?= [.,;:])|(?=[\s.,;:)]|$))"
)
ONLY_NUMBERS = re.compile(r"\d{1,3}(?:\s*[,;–—-]\s*\d{1,3})*[,;–—-]?")


def read_tei(content: bytes) -> RawDocument:
    root = parse_xml(content)
    if root.tag != f"{TEI}TEI":
        raise ExtractionError(ExtractionFailure.UNREADABLE)
    try:
        return _TeiReader(root).read()
    except RecursionError:
        raise ExtractionError(ExtractionFailure.TOO_COMPLEX) from None


class _TeiReader:
    def __init__(self, root: Element) -> None:
        self._root = root
        self._paragraphs: list[RawParagraph] = []
        self._notes: list[Element] = []
        self._anchors: dict[str, Anchor] = {}

    def read(self) -> RawDocument:
        title = self._root.find(f"{TEI}teiHeader/{TEI}fileDesc/{TEI}titleStmt/{TEI}title")
        if title is not None:
            self._add_paragraph(title, ParagraphKind.HEADING)
        for path in (f"{TEI}teiHeader/{TEI}profileDesc/{TEI}abstract", f"{TEI}text/{TEI}body"):
            section = self._root.find(path)
            if section is not None:
                self._walk(section)
        for annex in self._root.iterfind(f"{TEI}text/{TEI}back/{TEI}div[@type='annex']"):
            self._walk(annex)
        for note in self._notes:
            anchor = self._anchors.get(note.get(IDENTIFIER, ""))
            self._add_paragraph(note, ParagraphKind.FOOTNOTE, anchor)
        if all(item.kind is ParagraphKind.HEADING for item in self._paragraphs):
            raise ExtractionError(ExtractionFailure.NO_TEXT)
        references = tuple(self._read_references())
        if any(item.superscripts for item in self._paragraphs):
            keys = {item.number: item.key for item in references if item.number}
            self._paragraphs = [_add_lost_superscripts(item, keys) for item in self._paragraphs]
        return RawDocument(
            format=DocumentFormat.PDF, paragraphs=tuple(self._paragraphs), references=references
        )

    def _walk(self, parent: Element) -> None:
        for element in parent:
            match element.tag.removeprefix(TEI):
                case "head":
                    self._add_paragraph(element, ParagraphKind.HEADING)
                case "p" | "figDesc" | "item":
                    self._add_paragraph(element, ParagraphKind.BODY)
                case "cell":
                    self._add_paragraph(element, ParagraphKind.TABLE)
                case "note":
                    self._notes.append(element)
                case "formula":
                    continue
                case _:
                    self._walk(element)

    def _add_paragraph(
        self, element: Element, kind: ParagraphKind, anchor: Anchor | None = None
    ) -> None:
        buffer = TextBuffer()
        hints: list[CitationHint] = []
        superscripts: list[TextSpan] = []
        self._read_inline(element, buffer, hints, superscripts)
        if buffer.text:
            self._paragraphs.append(
                RawParagraph(
                    text=buffer.text,
                    kind=kind,
                    page=_page(element),
                    superscripts=tuple(superscripts),
                    hints=tuple(hints),
                    anchor=anchor,
                )
            )

    def _read_inline(
        self,
        element: Element,
        buffer: TextBuffer,
        hints: list[CitationHint],
        superscripts: list[TextSpan],
    ) -> None:
        buffer.append(element.text or "")
        for child in element:
            kind = child.get("type") if child.tag == f"{TEI}ref" else None
            target = child.get("target", "").removeprefix("#")
            start = buffer.position
            if child.tag == f"{TEI}lb":
                buffer.append(" ")
            if kind == "foot":
                # El número de la llamada no es parte de la frase.
                self._anchors[target] = Anchor(len(self._paragraphs), start)
            else:
                self._read_inline(child, buffer, hints, superscripts)
            span = buffer.span_from(start) if kind == "bibr" else None
            if span:
                keys = (target,) if target else ()
                hints.append(CitationHint(span=span, keys=keys, page=_page(child), is_exact=False))
                # GROBID no conserva el formato: un número suelto era un superíndice.
                if ONLY_NUMBERS.fullmatch(clean("".join(child.itertext()))):
                    superscripts.append(span)
            buffer.append(child.tail or "")

    def _read_references(self) -> Iterator[DetectedReference]:
        listed = list(self._root.iterfind(f"{TEI}text/{TEI}back//{TEI}listBibl/{TEI}biblStruct"))
        raw_texts = [_raw_text(item) for item in listed]
        for item, text, entry in zip(listed, raw_texts, read_entries(raw_texts), strict=True):
            self._paragraphs.append(
                RawParagraph(text=text, kind=ParagraphKind.REFERENCE, page=_page(item))
            )
            yield _complete(_read_reference(item), entry)


def _add_lost_superscripts(paragraph: RawParagraph, keys: Mapping[int, str]) -> RawParagraph:
    """GROBID deja algunos superíndices como un número más: «memoria7.» o «memoria 7 .»."""
    if paragraph.kind is ParagraphKind.REFERENCE:
        return paragraph
    taken = [hint.span for hint in paragraph.hints]
    found = []
    for match in LOST_SUPERSCRIPT.finditer(paragraph.text):
        span = TextSpan(*match.span("numbers"))
        numbers = read_numbers(match["numbers"])
        is_free = all(span.end <= other.start or other.end <= span.start for other in taken)
        if is_free and numbers and all(number in keys for number in numbers):
            cited = tuple(keys[number] for number in numbers)
            found.append(CitationHint(span=span, keys=cited, is_exact=False))
    hints = sorted([*paragraph.hints, *found], key=lambda hint: hint.span.start)
    return replace(paragraph, hints=tuple(hints))


def _complete(reference: DetectedReference, entry: DetectedReference) -> DetectedReference:
    """Combina lo que leyó GROBID con el texto de la entrada.

    GROBID parte los apellidos compuestos y quita la letra de las páginas electrónicas.
    """
    has_initials = entry.authors and all(author.endswith(".") for author in entry.authors)
    return replace(
        reference,
        original_text=entry.original_text,
        number=entry.number,
        year_suffix=entry.year_suffix,
        title=reference.title or entry.title,
        authors=entry.authors if has_initials else reference.authors or entry.authors,
        volume=entry.volume or reference.volume,
        pages=entry.pages or reference.pages,
        year=reference.year or entry.year,
        doi=reference.doi or entry.doi,
        url=reference.url or entry.url,
    )


def _read_reference(item: Element) -> DetectedReference:
    article = item.find(f"{TEI}analytic")
    container = item.find(f"{TEI}monogr")
    scope = article if article is not None else container
    title = _text(scope, f"{TEI}title")
    container_title = _text(container, f"{TEI}title") if article is not None else None
    date = item.find(f".//{TEI}imprint/{TEI}date")
    year = re.match(r"\d{4}", date.get("when", "")) if date is not None else None
    pointer = item.find(f".//{TEI}ptr")
    volume = _text(item, f".//{TEI}biblScope[@unit='volume']")
    return DetectedReference(
        key=item.get(IDENTIFIER, ""),
        title=title or container_title,
        authors=tuple(_authors(item)),
        year=int(year[0]) if year else None,
        venue=container_title if title else None,
        volume=volume,
        pages=_pages(item.find(f".//{TEI}biblScope[@unit='page']")),
        doi=find_doi(_text(item, f".//{TEI}idno[@type='DOI']") or ""),
        url=pointer.get("target") if pointer is not None else None,
        type=ReferenceType.ARTICLE if article is not None and volume else ReferenceType.OTHER,
    )


def _authors(item: Element) -> Iterator[str]:
    for author in item.iterfind(f".//{TEI}author"):
        surname = _text(author, f"{TEI}persName/{TEI}surname")
        forenames = [
            clean("".join(name.itertext()))
            for name in author.iterfind(f"{TEI}persName/{TEI}forename")
        ]
        given = " ".join(f"{name}." if len(name) == 1 else name for name in forenames if name)
        if surname:
            yield f"{surname}, {given}" if given else surname
        elif organization := _text(author, f"{TEI}orgName"):
            yield organization


def _pages(scope: Element | None) -> str | None:
    if scope is None:
        return None
    first, last = scope.get("from"), scope.get("to")
    return f"{first}-{last}" if first and last else first or clean(scope.text or "") or None


def _raw_text(item: Element) -> str:
    raw = _text(item, f"{TEI}note[@type='raw_reference']")
    return raw or clean(" ".join(item.itertext())) or "—"


def _text(parent: Element | None, path: str) -> str | None:
    found = parent.find(path) if parent is not None else None
    return clean("".join(found.itertext())) or None if found is not None else None


def _page(element: Element) -> int | None:
    """Las coordenadas son «página,x,y,ancho,alto», separadas por punto y coma."""
    page = element.get("coords", "").partition(",")[0]
    return int(page) if page.isascii() and page.isdigit() and int(page) > 0 else None
