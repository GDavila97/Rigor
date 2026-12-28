from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from rigor.adapters.postgres.tables.base import Base, Identified, enum_type, parent
from rigor.domain.projects import (
    AnalysisLevel,
    DocumentFormat,
    DocumentStatus,
    ProjectStatus,
    ReferenceFileSource,
)


class ProjectRow(Identified, Base):
    __tablename__ = "project"

    name: Mapped[str]
    description: Mapped[str | None]
    # Sin cascada: borrar a un usuario exige borrar antes sus proyectos, con sus archivos.
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[ProjectStatus] = mapped_column(enum_type(ProjectStatus, "project_status"))
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class DocumentVersionRow(Identified, Base):
    __tablename__ = "document_version"
    __table_args__ = (
        UniqueConstraint("project_id", "number"),
        CheckConstraint("number >= 1", name="number_positive"),
    )

    project_id: Mapped[UUID] = parent("project.id")
    number: Mapped[int]
    file_name: Mapped[str]
    format: Mapped[DocumentFormat] = mapped_column(enum_type(DocumentFormat, "document_format"))
    sha256: Mapped[str]
    file_path: Mapped[str]
    analysis_level: Mapped[AnalysisLevel] = mapped_column(
        enum_type(AnalysisLevel, "analysis_level")
    )
    status: Mapped[DocumentStatus] = mapped_column(enum_type(DocumentStatus, "document_status"))
    extracted_text_path: Mapped[str | None]
    extraction_warnings: Mapped[list[str]] = mapped_column(JSONB)
    created_at: Mapped[datetime]


class ReferenceFileRow(Identified, Base):
    __tablename__ = "reference_file"

    document_version_id: Mapped[UUID] = parent("document_version.id", index=True)
    source: Mapped[ReferenceFileSource] = mapped_column(
        enum_type(ReferenceFileSource, "reference_file_source")
    )
    file_path: Mapped[str]
    sha256: Mapped[str]
    created_at: Mapped[datetime]
