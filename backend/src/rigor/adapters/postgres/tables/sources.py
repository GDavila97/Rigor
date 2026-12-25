from datetime import datetime
from uuid import UUID

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import CheckConstraint, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from rigor.adapters.postgres.tables.base import Base, Identified, enum_type, parent
from rigor.domain.sources import EvidenceLevel, SourceOrigin

# Cambiarla exige una migración que recalcule los vectores.
EMBEDDING_DIMENSION = 768

EVIDENCE_LEVEL = enum_type(EvidenceLevel, "evidence_level")


class SharedFileRow(Identified, Base):
    __tablename__ = "shared_file"
    __table_args__ = (CheckConstraint("use_count >= 0", name="use_count_not_negative"),)

    sha256: Mapped[str] = mapped_column(unique=True)
    file_path: Mapped[str] = mapped_column(unique=True)
    use_count: Mapped[int]
    created_at: Mapped[datetime]


class SourceTextRow(Identified, Base):
    __tablename__ = "source_text"
    __table_args__ = (
        CheckConstraint("(source IS NULL) = (level = 'none')", name="source_when_available"),
        CheckConstraint(
            "shared_file_id IS NULL OR source = 'open_access'", name="only_open_access_is_shared"
        ),
        CheckConstraint("page_count >= 1", name="page_count_positive"),
    )

    reference_id: Mapped[UUID] = parent("reference.id", index=True)
    shared_file_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("shared_file.id", ondelete="RESTRICT"), index=True
    )
    level: Mapped[EvidenceLevel] = mapped_column(EVIDENCE_LEVEL)
    source: Mapped[SourceOrigin | None] = mapped_column(enum_type(SourceOrigin, "source_origin"))
    origin_url: Mapped[str | None]
    file_path: Mapped[str | None]
    extracted_text_path: Mapped[str | None]
    sha256: Mapped[str | None]
    page_count: Mapped[int | None]
    language: Mapped[str | None]
    created_at: Mapped[datetime]


class PassageRow(Identified, Base):
    __tablename__ = "passage"
    __table_args__ = (
        CheckConstraint("page >= 1", name="page_positive"),
        CheckConstraint("start_offset >= 0 AND end_offset > start_offset", name="span_valid"),
        CheckConstraint(
            "(embedding IS NULL) = (embedding_model_id IS NULL)", name="embedding_has_model"
        ),
        Index(
            "ix_passage_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    source_text_id: Mapped[UUID] = parent("source_text.id", index=True)
    page: Mapped[int | None]
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    text: Mapped[str]
    embedding: Mapped[list[float] | None] = mapped_column(VECTOR(EMBEDDING_DIMENSION))
    embedding_model_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("model_version.id", ondelete="RESTRICT"), index=True
    )
