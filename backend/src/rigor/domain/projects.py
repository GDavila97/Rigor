from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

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
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_positive("number", self.number)
        require_text("file_name", self.file_name, MAX_FILE_NAME_LENGTH)
        require_timezone("created_at", self.created_at)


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
