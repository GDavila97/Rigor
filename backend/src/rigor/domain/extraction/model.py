"""Lo que un lector obtiene de un documento, antes de guardarlo."""

from dataclasses import dataclass
from enum import StrEnum

from rigor.domain.bibliography import ReferenceDataSource, ReferenceType
from rigor.domain.citations import CitationStyle
from rigor.domain.projects import DocumentFormat, ExtractionWarning
from rigor.domain.values import TextSpan


class ParagraphKind(StrEnum):
    BODY = "body"
    HEADING = "heading"
    TABLE = "table"
    FOOTNOTE = "footnote"
    REFERENCE = "reference"


@dataclass(frozen=True, slots=True, kw_only=True)
class CitationHint:
    """Cita que señala el propio archivo. `is_exact` distingue sus datos de una estimación."""

    span: TextSpan
    keys: tuple[str, ...]
    cited_page: str | None = None
    page: int | None = None
    is_exact: bool = True


@dataclass(frozen=True, slots=True)
class Anchor:
    """Dónde aparece en el texto la llamada a una nota al pie."""

    paragraph: int
    offset: int


@dataclass(frozen=True, slots=True, kw_only=True)
class RawParagraph:
    text: str
    kind: ParagraphKind = ParagraphKind.BODY
    page: int | None = None
    superscripts: tuple[TextSpan, ...] = ()
    hints: tuple[CitationHint, ...] = ()
    anchor: Anchor | None = None
    is_list_item: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class DetectedReference:
    key: str
    original_text: str | None = None
    data_source: ReferenceDataSource = ReferenceDataSource.DOCUMENT
    title: str | None = None
    authors: tuple[str, ...] = ()
    year: int | None = None
    year_suffix: str = ""
    number: int | None = None
    venue: str | None = None
    volume: str | None = None
    pages: str | None = None
    doi: str | None = None
    isbn: str | None = None
    url: str | None = None
    abstract: str | None = None
    type: ReferenceType = ReferenceType.OTHER


@dataclass(frozen=True, slots=True, kw_only=True)
class RawDocument:
    format: DocumentFormat
    paragraphs: tuple[RawParagraph, ...]
    references: tuple[DetectedReference, ...] = ()
    warnings: frozenset[ExtractionWarning] = frozenset()


@dataclass(frozen=True, slots=True, kw_only=True)
class Paragraph:
    """`start` es la posición de su primer carácter en el texto completo."""

    text: str
    kind: ParagraphKind
    page: int | None
    start: int


@dataclass(frozen=True, slots=True)
class DetectedLink:
    key: str
    confidence: float


@dataclass(frozen=True, slots=True, kw_only=True)
class DetectedCitation:
    paragraph: int
    page: int | None
    span: TextSpan
    sentence: str
    marker: str
    style: CitationStyle
    quoted_text: str | None = None
    cited_page: str | None = None
    links: tuple[DetectedLink, ...] = ()
    missing_keys: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Extraction:
    paragraphs: tuple[Paragraph, ...]
    citations: tuple[DetectedCitation, ...]
    references: tuple[DetectedReference, ...]
    warnings: frozenset[ExtractionWarning]
