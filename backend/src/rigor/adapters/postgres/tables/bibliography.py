from datetime import date, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from rigor.adapters.postgres.tables.base import Base, Identified, enum_type, parent
from rigor.domain.bibliography import (
    BibliographicProvider,
    ReferenceDataSource,
    ReferenceType,
    ResolutionStatus,
    RetractionStatus,
)
from rigor.domain.validation import JsonObject


class ReferenceRow(Identified, Base):
    __tablename__ = "reference"
    __table_args__ = (
        # Se comprueba al confirmar: otra extracción puede intercambiar dos claves.
        UniqueConstraint("document_version_id", "key", deferrable=True, initially="DEFERRED"),
        CheckConstraint("position >= 1", name="position_positive"),
    )

    document_version_id: Mapped[UUID] = parent("document_version.id")
    position: Mapped[int]
    key: Mapped[str]
    original_text: Mapped[str | None]
    data_source: Mapped[ReferenceDataSource] = mapped_column(
        enum_type(ReferenceDataSource, "reference_data_source")
    )
    title: Mapped[str | None]
    authors: Mapped[list[str]] = mapped_column(JSONB)
    year: Mapped[int | None]
    venue: Mapped[str | None]
    volume: Mapped[str | None]
    pages: Mapped[str | None]
    doi: Mapped[str | None] = mapped_column(index=True)
    isbn: Mapped[str | None]
    url: Mapped[str | None]
    abstract: Mapped[str | None]
    type: Mapped[ReferenceType] = mapped_column(enum_type(ReferenceType, "reference_type"))
    corrected_at: Mapped[datetime | None]
    dismissed_at: Mapped[datetime | None]


class ReferenceResolutionRow(Identified, Base):
    __tablename__ = "reference_resolution"
    __table_args__ = (
        CheckConstraint("match_score BETWEEN 0 AND 1", name="match_score_range"),
        CheckConstraint(
            "provider IS NOT NULL OR status IN ('not_found', 'unverifiable')",
            name="provider_when_located",
        ),
    )

    reference_id: Mapped[UUID] = parent("reference.id", unique=True)
    status: Mapped[ResolutionStatus] = mapped_column(
        enum_type(ResolutionStatus, "resolution_status")
    )
    provider: Mapped[BibliographicProvider | None] = mapped_column(
        enum_type(BibliographicProvider, "bibliographic_provider")
    )
    external_id: Mapped[str | None]
    match_score: Mapped[float | None]
    found_record: Mapped[JsonObject | None] = mapped_column(JSONB(none_as_null=True))
    differences: Mapped[list[JsonObject]] = mapped_column(JSONB)
    retraction_status: Mapped[RetractionStatus] = mapped_column(
        enum_type(RetractionStatus, "retraction_status")
    )
    retraction_date: Mapped[date | None]
    published_version_doi: Mapped[str | None]
    resolved_at: Mapped[datetime]
