from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from rigor.domain.validation import (
    JsonObject,
    JsonValue,
    require,
    require_fraction,
    require_positive,
    require_text,
    require_timezone,
    utc_now,
)


class ReferenceDataSource(StrEnum):
    DOCUMENT = "document"
    REFERENCE_MANAGER = "reference_manager"
    ZOTERO = "zotero"
    USER = "user"


class ReferenceType(StrEnum):
    ARTICLE = "article"
    BOOK = "book"
    CHAPTER = "chapter"
    THESIS = "thesis"
    REPORT = "report"
    WEB = "web"
    DATASET = "dataset"
    SOFTWARE = "software"
    OTHER = "other"


class ResolutionStatus(StrEnum):
    FOUND = "found"
    MISMATCHED = "mismatched"
    NOT_FOUND = "not_found"
    UNVERIFIABLE = "unverifiable"


class BibliographicProvider(StrEnum):
    CROSSREF = "crossref"
    OPENALEX = "openalex"
    ARXIV = "arxiv"
    SEMANTIC_SCHOLAR = "semantic_scholar"
    OPENLIBRARY = "openlibrary"


class RetractionStatus(StrEnum):
    NONE = "none"
    RETRACTED = "retracted"
    CORRECTED = "corrected"
    EXPRESSION_OF_CONCERN = "expression_of_concern"


@dataclass(frozen=True, slots=True, kw_only=True)
class Reference:
    id: UUID = field(default_factory=uuid4)
    document_version_id: UUID
    position: int
    key: str
    original_text: str | None = None
    data_source: ReferenceDataSource
    title: str | None = None
    authors: tuple[str, ...] = ()
    year: int | None = None
    venue: str | None = None
    volume: str | None = None
    pages: str | None = None
    doi: str | None = None
    isbn: str | None = None
    url: str | None = None
    abstract: str | None = None
    type: ReferenceType
    corrected_at: datetime | None = None
    dismissed_at: datetime | None = None

    def __post_init__(self) -> None:
        require_positive("position", self.position)
        require_text("key", self.key)
        require_timezone("corrected_at", self.corrected_at)
        require_timezone("dismissed_at", self.dismissed_at)

    @property
    def is_from_user(self) -> bool:
        """Lo que añadió, corrigió o descartó una persona no lo cambia otra extracción."""
        return self.data_source is ReferenceDataSource.USER or bool(
            self.corrected_at or self.dismissed_at
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldDifference:
    field: str
    given: JsonValue
    found: JsonValue


@dataclass(frozen=True, slots=True, kw_only=True)
class ReferenceResolution:
    id: UUID = field(default_factory=uuid4)
    reference_id: UUID
    status: ResolutionStatus
    provider: BibliographicProvider | None = None
    external_id: str | None = None
    match_score: float | None = None
    found_record: JsonObject | None = None
    differences: tuple[FieldDifference, ...] = ()
    retraction_status: RetractionStatus = RetractionStatus.NONE
    retraction_date: date | None = None
    published_version_doi: str | None = None
    resolved_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        located = self.status in {ResolutionStatus.FOUND, ResolutionStatus.MISMATCHED}
        require(
            not located or self.provider is not None,
            "provider",
            "es obligatorio si la referencia se encontró",
        )
        require_fraction("match_score", self.match_score)
        require_timezone("resolved_at", self.resolved_at)
