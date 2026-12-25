from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID, uuid4

from rigor.domain.validation import JsonObject, require, require_positive, require_text
from rigor.domain.values import TextSpan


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

    def __post_init__(self) -> None:
        require_positive("page", self.page)
        require_positive("paragraph", self.paragraph)
        require_text("sentence", self.sentence)
        require_text("marker", self.marker)
        if self.quoted_text is not None:
            require_text("quoted_text", self.quoted_text)

    @property
    def is_quotation(self) -> bool:
        return self.quoted_text is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class CitationReference:
    citation_id: UUID
    reference_id: UUID
    position: int

    def __post_init__(self) -> None:
        require_positive("position", self.position)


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
