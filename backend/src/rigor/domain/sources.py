from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from rigor.domain.validation import (
    require,
    require_positive,
    require_text,
    require_timezone,
    utc_now,
)
from rigor.domain.values import Sha256, StoragePath, TextSpan


class EvidenceLevel(StrEnum):
    FULL_TEXT = "full_text"
    ABSTRACT = "abstract"
    NONE = "none"


class SourceOrigin(StrEnum):
    USER_PDF = "user_pdf"
    ZOTERO = "zotero"
    OPEN_ACCESS = "open_access"
    REFERENCE_MANAGER = "reference_manager"
    API_ABSTRACT = "api_abstract"


@dataclass(frozen=True, slots=True, kw_only=True)
class SharedFile:
    id: UUID = field(default_factory=uuid4)
    sha256: Sha256
    file_path: StoragePath
    use_count: int = 1
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require(self.use_count >= 0, "use_count", "debe ser 0 o mayor")
        require_timezone("created_at", self.created_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceText:
    id: UUID = field(default_factory=uuid4)
    reference_id: UUID
    shared_file_id: UUID | None = None
    level: EvidenceLevel
    source: SourceOrigin | None = None
    origin_url: str | None = None
    file_path: StoragePath | None = None
    extracted_text_path: StoragePath | None = None
    sha256: Sha256 | None = None
    page_count: int | None = None
    language: str | None = None
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require(
            (self.source is None) == (self.level is EvidenceLevel.NONE),
            "source",
            "es obligatorio, salvo que no haya texto disponible",
        )
        require(
            self.shared_file_id is None or self.source is SourceOrigin.OPEN_ACCESS,
            "shared_file_id",
            "solo se comparten fuentes de acceso abierto",
        )
        require_positive("page_count", self.page_count)
        require_timezone("created_at", self.created_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class Passage:
    id: UUID = field(default_factory=uuid4)
    source_text_id: UUID
    page: int | None = None
    span: TextSpan
    text: str
    embedding: tuple[float, ...] | None = field(default=None, repr=False)
    embedding_model_id: UUID | None = None

    def __post_init__(self) -> None:
        require_positive("page", self.page)
        require_text("text", self.text)
        require(
            (self.embedding is None) == (self.embedding_model_id is None),
            "embedding_model_id",
            "el vector y su modelo se registran juntos",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PassageMatch:
    passage: Passage
    distance: float
