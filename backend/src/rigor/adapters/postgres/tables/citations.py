from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Computed, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from rigor.adapters.postgres.tables.base import Base, Identified, enum_type, parent
from rigor.domain.citations import CitationStyle, SpecialCheckResult, SpecialCheckType
from rigor.domain.validation import JsonObject
from rigor.domain.values import RecordOrigin


class CitationRow(Identified, Base):
    __tablename__ = "citation"
    __table_args__ = (
        CheckConstraint("page >= 1", name="page_positive"),
        CheckConstraint("paragraph >= 1", name="paragraph_positive"),
        CheckConstraint("start_offset >= 0 AND end_offset > start_offset", name="span_valid"),
        Index(None, "document_version_id", "page"),
    )

    document_version_id: Mapped[UUID] = parent("document_version.id")
    page: Mapped[int | None]
    paragraph: Mapped[int | None]
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    sentence: Mapped[str]
    marker: Mapped[str]
    style: Mapped[CitationStyle] = mapped_column(enum_type(CitationStyle, "citation_style"))
    is_quotation: Mapped[bool] = mapped_column(Computed("quoted_text IS NOT NULL", persisted=True))
    quoted_text: Mapped[str | None]
    cited_page: Mapped[str | None]
    missing_keys: Mapped[list[str]] = mapped_column(JSONB)
    corrected_at: Mapped[datetime | None]
    dismissed_at: Mapped[datetime | None]


class CitationReferenceRow(Base):
    __tablename__ = "citation_reference"
    __table_args__ = (
        UniqueConstraint("citation_id", "position"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
    )

    citation_id: Mapped[UUID] = parent("citation.id", primary_key=True)
    reference_id: Mapped[UUID] = parent("reference.id", primary_key=True, index=True)
    position: Mapped[int]
    confidence: Mapped[float]
    origin: Mapped[RecordOrigin] = mapped_column(enum_type(RecordOrigin, "record_origin"))


class ClaimRow(Identified, Base):
    __tablename__ = "claim"
    __table_args__ = (
        UniqueConstraint("citation_id", "position"),
        CheckConstraint("position >= 1", name="position_positive"),
    )

    citation_id: Mapped[UUID] = parent("citation.id")
    position: Mapped[int]
    text: Mapped[str]
    figures: Mapped[list[JsonObject]] = mapped_column(JSONB)


class SpecialCheckRow(Identified, Base):
    __tablename__ = "special_check"
    __table_args__ = (
        CheckConstraint("page >= 1", name="page_positive"),
        CheckConstraint("(found IS NULL) = (result = 'not_found')", name="found_matches_result"),
    )

    claim_id: Mapped[UUID] = parent("claim.id", index=True)
    type: Mapped[SpecialCheckType] = mapped_column(
        enum_type(SpecialCheckType, "special_check_type")
    )
    expected: Mapped[str]
    found: Mapped[str | None]
    result: Mapped[SpecialCheckResult] = mapped_column(
        enum_type(SpecialCheckResult, "special_check_result")
    )
    page: Mapped[int | None]
