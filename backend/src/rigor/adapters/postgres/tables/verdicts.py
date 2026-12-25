from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from rigor.adapters.postgres.tables.base import Base, Identified, enum_type, parent
from rigor.adapters.postgres.tables.sources import EVIDENCE_LEVEL
from rigor.domain.sources import EvidenceLevel
from rigor.domain.validation import JsonObject
from rigor.domain.verdicts import VerdictLabel

VERDICT_LABEL = enum_type(VerdictLabel, "verdict_label")


class VerdictRow(Identified, Base):
    __tablename__ = "verdict"
    __table_args__ = (
        UniqueConstraint("claim_id", "reference_id"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
    )

    claim_id: Mapped[UUID] = parent("claim.id")
    reference_id: Mapped[UUID] = parent("reference.id", index=True)
    label: Mapped[VerdictLabel] = mapped_column(VERDICT_LABEL, index=True)
    confidence: Mapped[float]
    evidence_passage_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("passage.id", ondelete="SET NULL"), index=True
    )
    evidence_level: Mapped[EvidenceLevel] = mapped_column(EVIDENCE_LEVEL, index=True)
    explanation: Mapped[str | None]
    model_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("model_version.id", ondelete="RESTRICT"), index=True
    )
    created_at: Mapped[datetime]


class CombinedVerdictRow(Identified, Base):
    __tablename__ = "combined_verdict"

    citation_id: Mapped[UUID] = parent("citation.id", unique=True)
    label: Mapped[VerdictLabel] = mapped_column(VERDICT_LABEL)
    rule: Mapped[str]


class VerdictTraceRow(Identified, Base):
    __tablename__ = "verdict_trace"

    verdict_id: Mapped[UUID] = parent("verdict.id", unique=True)
    steps: Mapped[list[JsonObject]] = mapped_column(JSONB)
    candidates: Mapped[list[JsonObject]] = mapped_column(JSONB)
    internals_path: Mapped[str | None]
    layer_summary: Mapped[list[JsonObject]] = mapped_column(JSONB)
