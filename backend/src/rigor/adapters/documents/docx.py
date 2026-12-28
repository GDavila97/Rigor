"""Lee un DOCX a partir de su XML. No sigue relaciones externas ni abre macros."""

import base64
import binascii
import json
import re
import zipfile
import zlib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from xml.etree.ElementTree import Element

from rigor.adapters.documents.csl import read_csl
from rigor.adapters.documents.xml import parse_xml
from rigor.domain.extraction.model import (
    Anchor,
    CitationHint,
    DetectedReference,
    ParagraphKind,
    RawDocument,
    RawParagraph,
)
from rigor.domain.extraction.text import TextBuffer, clean, fold
from rigor.domain.projects import DocumentFormat, ExtractionWarning
from rigor.domain.values import TextSpan
from rigor.ports.extractor import ExtractionError, ExtractionFailure, SourceDocument

MAX_PART_BYTES = 40 * 1024 * 1024
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
RELATIONSHIP = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
VALUE = f"{WORD}val"
MACRO_FILES = ("vbaproject.bin", "vbadata.xml")
MENDELEY_CONTROL = "MENDELEY_CITATION_v3_"
MENDELEY_BIBLIOGRAPHY = "MENDELEY_BIBLIOGRAPHY"
CITATION_FIELD = re.compile(r"\bCSL_CITATION\b")
BIBLIOGRAPHY_FIELD = re.compile(r"\bZOTERO_BIBL\b|\bCSL_BIBLIOGRAPHY\b")
HEADING_STYLE = re.compile(r"(?:heading|titulo|encabezado) \d")
PAGE_LOCATORS = {None, "", "page"}
# Texto eliminado o movido con el control de cambios, y dibujos con su propio texto.
SKIPPED = {
    f"{WORD}{name}" for name in ("del", "moveFrom", "pPr", "rPr", "sdtPr", "drawing", "pict")
} | {"{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"}


@dataclass(slots=True)
class _Field:
    instruction: str = ""
    is_result: bool = False
    start: int = 0


@dataclass(slots=True)
class _OpenParagraph:
    kind: ParagraphKind
    page: int | None
    buffer: TextBuffer = field(default_factory=TextBuffer)
    superscripts: list[TextSpan] = field(default_factory=list)
    hints: list[CitationHint] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _Styles:
    headings: frozenset[str]
    superscripts: frozenset[str]


class DocxExtractor:
    def read(self, document: SourceDocument) -> RawDocument:
        try:
            with zipfile.ZipFile(document.content) as package:
                return _DocumentReader(package).read()
        except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError):
            raise ExtractionError(ExtractionFailure.UNREADABLE) from None
        except RecursionError:
            raise ExtractionError(ExtractionFailure.TOO_COMPLEX) from None


class _DocumentReader:
    def __init__(self, package: zipfile.ZipFile) -> None:
        self._package = package
        self._names = set(package.namelist())
        self._styles = self._read_styles()
        self._paragraphs: list[RawParagraph] = []
        self._anchors: dict[tuple[str, str], Anchor] = {}
        self._references: dict[str, DetectedReference] = {}
        self._fields: list[_Field] = []
        self._current: _OpenParagraph | None = None
        self._bibliography_controls = 0
        self._page: int | None = None

    def read(self) -> RawDocument:
        body = self._read_part("word/document.xml")
        # Word anota dónde terminó cada página la última vez que mostró el documento.
        if body.find(f".//{WORD}lastRenderedPageBreak") is not None:
            self._page = 1
        self._walk(body, ParagraphKind.BODY)
        self._page = None
        for part, tag in (("footnotes", "footnote"), ("endnotes", "endnote")):
            if f"word/{part}.xml" in self._names:
                self._read_notes(self._read_part(f"word/{part}.xml"), tag)
        if not self._paragraphs:
            raise ExtractionError(ExtractionFailure.NO_TEXT)
        return RawDocument(
            format=DocumentFormat.DOCX,
            paragraphs=tuple(self._paragraphs),
            references=tuple(self._references.values()),
            warnings=frozenset(self._find_warnings()),
        )

    def _read_part(self, name: str) -> Element:
        with self._package.open(name) as part:
            content = part.read(MAX_PART_BYTES + 1)
        if len(content) > MAX_PART_BYTES:
            raise ExtractionError(ExtractionFailure.TOO_COMPLEX)
        return parse_xml(content)

    def _read_styles(self) -> _Styles:
        headings, superscripts = set(), set()
        if "word/styles.xml" in self._names:
            for style in self._read_part("word/styles.xml").iter(f"{WORD}style"):
                identifier = style.get(f"{WORD}styleId", "")
                name = style.find(f"{WORD}name")
                if name is not None and HEADING_STYLE.match(fold(name.get(VALUE, ""))):
                    headings.add(identifier)
                if _is_superscript(style.find(f"{WORD}rPr")):
                    superscripts.add(identifier)
        return _Styles(frozenset(headings), frozenset(superscripts))

    def _find_warnings(self) -> Iterator[ExtractionWarning]:
        if any(name.lower().endswith(MACRO_FILES) for name in self._names):
            yield ExtractionWarning.MACROS_IGNORED
        for name in self._names:
            if name.endswith(".rels") and any(
                relationship.get("TargetMode") == "External"
                and not relationship.get("Type", "").endswith("/hyperlink")
                for relationship in self._read_part(name).iter(RELATIONSHIP)
            ):
                yield ExtractionWarning.EXTERNAL_CONTENT_IGNORED

    def _read_notes(self, part: Element, tag: str) -> None:
        for note in part.iter(f"{WORD}{tag}"):
            anchor = self._anchors.get((tag, note.get(f"{WORD}id", "")))
            first = len(self._paragraphs)
            if anchor is None or anchor.paragraph >= first:
                continue
            self._walk(note, ParagraphKind.FOOTNOTE)
            for position in range(first, len(self._paragraphs)):
                self._paragraphs[position] = replace(self._paragraphs[position], anchor=anchor)

    def _walk(self, parent: Element, kind: ParagraphKind) -> None:
        for element in parent:
            match element.tag.removeprefix(WORD):
                case "p":
                    self._read_paragraph(element, kind)
                case "tbl":
                    self._walk(element, ParagraphKind.TABLE)
                case "sdt":
                    self._read_control(element, kind)
                case "fldSimple":
                    self._open_field(element.get(f"{WORD}instr", ""))
                    self._walk(element, kind)
                    self._close_field()
                case "r" if self._current:
                    self._read_run(element, self._current)
                case _ if element.tag not in SKIPPED:
                    self._walk(element, kind)

    def _read_paragraph(self, element: Element, kind: ParagraphKind) -> None:
        properties = element.find(f"{WORD}pPr")
        if kind is ParagraphKind.BODY and self._is_heading(properties):
            kind = ParagraphKind.HEADING
        outer, self._current = self._current, _OpenParagraph(kind, self._page)
        # Un campo que empezó en un párrafo anterior continúa al inicio de este.
        for item in self._fields:
            item.start = 0
        in_bibliography = self._is_in_bibliography()
        self._walk(element, kind)
        current, self._current = self._current, outer
        text = current.buffer.text
        if not text:
            return
        if in_bibliography or self._is_in_bibliography():
            current.kind = ParagraphKind.REFERENCE
        self._paragraphs.append(
            RawParagraph(
                text=text,
                kind=current.kind,
                page=current.page,
                superscripts=tuple(current.superscripts),
                hints=tuple(current.hints),
                is_list_item=properties is not None and properties.find(f"{WORD}numPr") is not None,
            )
        )

    def _is_heading(self, properties: Element | None) -> bool:
        if properties is None:
            return False
        style = properties.find(f"{WORD}pStyle")
        return properties.find(f"{WORD}outlineLvl") is not None or (
            style is not None and style.get(VALUE) in self._styles.headings
        )

    def _read_control(self, element: Element, kind: ParagraphKind) -> None:
        """Mendeley Cite guarda cada cita en un control de contenido, con sus datos en base64."""
        tag = element.find(f"{WORD}sdtPr/{WORD}tag")
        value = tag.get(VALUE, "") if tag is not None else ""
        content = element.find(f"{WORD}sdtContent")
        if content is None:
            return
        if value.startswith(MENDELEY_BIBLIOGRAPHY):
            self._bibliography_controls += 1
            self._walk(content, kind)
            self._bibliography_controls -= 1
            return
        start = self._current.buffer.position if self._current else 0
        self._walk(content, kind)
        if value.startswith(MENDELEY_CONTROL) and self._current:
            self._add_citation(_decode(value.removeprefix(MENDELEY_CONTROL)), start)

    def _read_run(self, run: Element, paragraph: _OpenParagraph) -> None:
        start = paragraph.buffer.position
        for element in run:
            match element.tag.removeprefix(WORD):
                case "t":
                    self._append(element.text or "", paragraph)
                case "tab" | "br" | "cr":
                    self._append(" ", paragraph)
                case "noBreakHyphen":
                    self._append("-", paragraph)
                case "instrText" if self._fields:
                    self._fields[-1].instruction += element.text or ""
                case "fldChar":
                    self._read_field_character(element.get(f"{WORD}fldCharType"), paragraph)
                case "lastRenderedPageBreak" if self._page is not None:
                    self._page += 1
                    if not paragraph.buffer.position:
                        paragraph.page = self._page
                case "footnoteReference" | "endnoteReference" as name:
                    note = (name.removesuffix("Reference"), element.get(f"{WORD}id", ""))
                    self._anchors[note] = Anchor(len(self._paragraphs), paragraph.buffer.position)
        span = paragraph.buffer.span_from(start)
        if span and self._is_raised(run.find(f"{WORD}rPr")):
            paragraph.superscripts.append(span)

    def _append(self, text: str, paragraph: _OpenParagraph) -> None:
        # Entre la instrucción de un campo y su resultado puede haber texto que Word no muestra.
        if all(item.is_result for item in self._fields):
            paragraph.buffer.append(text)

    def _is_raised(self, properties: Element | None) -> bool:
        if properties is None:
            return False
        style = properties.find(f"{WORD}rStyle")
        return _is_superscript(properties) or (
            style is not None and style.get(VALUE) in self._styles.superscripts
        )

    def _read_field_character(self, kind: str | None, paragraph: _OpenParagraph) -> None:
        if kind == "begin":
            self._fields.append(_Field())
        elif kind == "separate" and self._fields:
            self._fields[-1].is_result = True
            self._fields[-1].start = paragraph.buffer.position
        elif kind == "end" and self._fields:
            self._close_field()

    def _open_field(self, instruction: str) -> None:
        start = self._current.buffer.position if self._current else 0
        self._fields.append(_Field(instruction, is_result=True, start=start))

    def _close_field(self) -> None:
        closed = self._fields.pop()
        if citation := CITATION_FIELD.search(closed.instruction):
            data = _first_object(closed.instruction[citation.end() :])
            self._add_citation(data, closed.start)

    def _is_in_bibliography(self) -> bool:
        return self._bibliography_controls > 0 or any(
            BIBLIOGRAPHY_FIELD.search(item.instruction) for item in self._fields
        )

    def _add_citation(self, data: Mapping[str, object], start: int) -> None:
        span = self._current.buffer.span_from(start) if self._current else None
        items = data.get("citationItems")
        if span is None or self._current is None or not isinstance(items, list):
            return
        keys, pages = [], []
        for item in items:
            if not isinstance(item, dict):
                continue
            metadata = item.get("itemData")
            if not isinstance(metadata, dict):
                continue
            key = _identify(item)
            self._references.setdefault(key, read_csl(key, metadata))
            keys.append(key)
            if item.get("locator") and item.get("label") in PAGE_LOCATORS:
                pages.append(clean(str(item["locator"])))
        if keys:
            self._current.hints.append(
                CitationHint(
                    span=span,
                    keys=tuple(dict.fromkeys(keys)),
                    cited_page="; ".join(pages) or None,
                )
            )


def _identify(item: Mapping[str, object]) -> str:
    """La misma obra citada dos veces comparte su URI; el `id` puede variar entre citas."""
    uris = item.get("uris") or item.get("uri")
    if isinstance(uris, list) and uris:
        return str(uris[0])
    metadata = item.get("itemData")
    return str(item.get("id") or (metadata.get("id") if isinstance(metadata, dict) else None))


def _is_superscript(properties: Element | None) -> bool:
    if properties is None:
        return False
    alignment = properties.find(f"{WORD}vertAlign")
    return alignment is not None and alignment.get(VALUE) == "superscript"


def _first_object(text: str) -> Mapping[str, object]:
    start = text.find("{")
    if start < 0:
        return {}
    try:
        value, _end = json.JSONDecoder().raw_decode(text, start)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _decode(encoded: str) -> Mapping[str, object]:
    try:
        content = base64.b64decode(encoded + "=" * (-len(encoded) % 4))
        return _first_object(content.decode())
    except (binascii.Error, UnicodeDecodeError):
        return {}
