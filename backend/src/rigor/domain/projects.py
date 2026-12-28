from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import Self
from uuid import UUID, uuid4

from rigor.domain.errors import InvalidTransitionError
from rigor.domain.validation import require_positive, require_text, require_timezone, utc_now
from rigor.domain.values import Sha256, StoragePath

MAX_PROJECT_NAME_LENGTH = 200
MAX_PROJECT_DESCRIPTION_LENGTH = 2000
MAX_FILE_NAME_LENGTH = 255


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    DELETING = "deleting"


class DocumentFormat(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    LATEX = "latex"


class AnalysisLevel(StrEnum):
    BASIC = "basic"
    STANDARD = "standard"
    FULL = "full"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    EXTRACTED = "extracted"
    CONFIRMED = "confirmed"
    ANALYZING = "analyzing"
    COMPLETED = "completed"
    FAILED = "failed"


class ReferenceFileSource(StrEnum):
    BIBTEX = "bibtex"
    RIS = "ris"
    CSL_JSON = "csl_json"
    ZOTERO = "zotero"
    DOCX_EMBEDDED = "docx_embedded"


class ExtractionWarning(StrEnum):
    """Algo que el lector no siguió o no encontró. Nunca lleva texto del documento."""

    INCLUDE_OUTSIDE_PROJECT = "include_outside_project"
    INCLUDE_NOT_FOUND = "include_not_found"
    INCLUDE_LOOP = "include_loop"
    CUSTOM_COMMANDS_IGNORED = "custom_commands_ignored"
    EXTERNAL_CONTENT_IGNORED = "external_content_ignored"
    MACROS_IGNORED = "macros_ignored"
    BIBLIOGRAPHY_NOT_FOUND = "bibliography_not_found"


@dataclass(frozen=True, slots=True, kw_only=True)
class Project:
    id: UUID = field(default_factory=uuid4)
    name: str
    description: str | None = None
    owner_id: UUID
    status: ProjectStatus = ProjectStatus.ACTIVE
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_text("name", self.name, MAX_PROJECT_NAME_LENGTH)
        if self.description is not None:
            require_text("description", self.description, MAX_PROJECT_DESCRIPTION_LENGTH)
        require_timezone("created_at", self.created_at)
        require_timezone("updated_at", self.updated_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class DocumentVersion:
    id: UUID = field(default_factory=uuid4)
    project_id: UUID
    number: int
    file_name: str
    format: DocumentFormat
    sha256: Sha256
    file_path: StoragePath
    analysis_level: AnalysisLevel
    status: DocumentStatus = DocumentStatus.UPLOADED
    extracted_text_path: StoragePath | None = None
    extraction_warnings: tuple[ExtractionWarning, ...] = ()
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_positive("number", self.number)
        require_text("file_name", self.file_name, MAX_FILE_NAME_LENGTH)
        require_timezone("created_at", self.created_at)

    def with_extraction(
        self, text_path: StoragePath, warnings: Iterable[ExtractionWarning]
    ) -> Self:
        """Lo extraído queda pendiente de confirmar, también si se había confirmado antes."""
        self._require_editable()
        return replace(
            self,
            status=DocumentStatus.EXTRACTED,
            extracted_text_path=text_path,
            extraction_warnings=tuple(sorted(warnings)),
        )

    def corrected(self) -> Self:
        if self.extracted_text_path is None:
            raise InvalidTransitionError("El documento todavía no se ha extraído")
        self._require_editable()
        return replace(self, status=DocumentStatus.EXTRACTED)

    def confirmed(self) -> Self:
        return replace(self.corrected(), status=DocumentStatus.CONFIRMED)

    def failed(self) -> Self:
        """Un fallo al repetir la extracción no invalida la anterior."""
        if self.status in {DocumentStatus.UPLOADED, DocumentStatus.ANALYZING}:
            return replace(self, status=DocumentStatus.FAILED)
        return self

    def require_extractable(self) -> None:
        self._require_editable()

    def _require_editable(self) -> None:
        if self.status in {DocumentStatus.ANALYZING, DocumentStatus.COMPLETED}:
            raise InvalidTransitionError("El documento ya se está analizando o ya se analizó")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReferenceFile:
    id: UUID = field(default_factory=uuid4)
    document_version_id: UUID
    source: ReferenceFileSource
    file_path: StoragePath
    sha256: Sha256
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_timezone("created_at", self.created_at)
