from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import Self
from uuid import UUID, uuid4

from rigor.domain.validation import (
    JsonObject,
    require,
    require_fraction,
    require_positive,
    require_text,
    require_timezone,
)
from rigor.domain.values import RecordOrigin, TextSpan


class CitationStyle(StrEnum):
    AUTHOR_YEAR = "author_year"
    NUMERIC = "numeric"
    SUPERSCRIPT = "superscript"
    LATEX = "latex"
    FOOTNOTE = "footnote"


class SpecialCheckType(StrEnum):
    QUOTATION = "quotation"
    FIGURE = "figure"


class SpecialCheckResult(StrEnum):
    MATCH = "match"
    MISMATCH = "mismatch"
    NOT_FOUND = "not_found"


@dataclass(frozen=True, slots=True, kw_only=True)
class Citation:
    id: UUID = field(default_factory=uuid4)
    document_version_id: UUID
    page: int | None = None
    paragraph: int | None = None
    span: TextSpan
    sentence: str
    marker: str
    style: CitationStyle
    quoted_text: str | None = None
    cited_page: str | None = None
    # Lo que la cita señala y no está en la bibliografía.
    missing_keys: tuple[str, ...] = ()
    corrected_at: datetime | None = None
    dismissed_at: datetime | None = None

    def __post_init__(self) -> None:
        require_positive("page", self.page)
        require_positive("paragraph", self.paragraph)
        require_text("sentence", self.sentence)
        require_text("marker", self.marker)
        if self.quoted_text is not None:
            require_text("quoted_text", self.quoted_text)
        require_timezone("corrected_at", self.corrected_at)
        require_timezone("dismissed_at", self.dismissed_at)

    @property
    def is_from_user(self) -> bool:
        """Lo que corrigió o descartó una persona no lo cambia otra extracción."""
        return bool(self.corrected_at or self.dismissed_at)

    def linked_by_user(self, missing_key: str | None, now: datetime) -> Self:
        """`missing_key` es la clave sin referencia que cubre el enlace nuevo."""
        if missing_key is None and len(self.missing_keys) == 1:
            missing_key = self.missing_keys[0]
        require(
            missing_key is None or missing_key in self.missing_keys,
            "missing_key",
            "no está entre las que le faltan a la cita",
        )
        pending = tuple(key for key in self.missing_keys if key != missing_key)
        return replace(self, missing_keys=pending, corrected_at=now)

    @property
    def is_quotation(self) -> bool:
        return self.quoted_text is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class CitationReference:
    citation_id: UUID
    reference_id: UUID
    position: int
    confidence: float = 1.0
    origin: RecordOrigin = RecordOrigin.EXTRACTION

    def __post_init__(self) -> None:
        require_positive("position", self.position)
        require_fraction("confidence", self.confidence)


@dataclass(frozen=True, slots=True, kw_only=True)
class Claim:
    id: UUID = field(default_factory=uuid4)
    citation_id: UUID
    position: int
    text: str
    figures: tuple[JsonObject, ...] = ()

    def __post_init__(self) -> None:
        require_positive("position", self.position)
        require_text("text", self.text)


@dataclass(frozen=True, slots=True, kw_only=True)
class SpecialCheck:
    id: UUID = field(default_factory=uuid4)
    claim_id: UUID
    type: SpecialCheckType
    expected: str
    found: str | None = None
    result: SpecialCheckResult
    page: int | None = None

    def __post_init__(self) -> None:
        require_text("expected", self.expected)
        require(
            (self.found is None) == (self.result is SpecialCheckResult.NOT_FOUND),
            "found",
            "es obligatorio, salvo que no se haya encontrado",
        )
        require_positive("page", self.page)
