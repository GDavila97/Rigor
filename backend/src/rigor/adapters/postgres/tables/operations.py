from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, Index, UniqueConstraint, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from rigor.adapters.postgres.tables.base import Base, Identified, enum_type, parent
from rigor.domain.jobs import JobStatus, JobType
from rigor.domain.operations import ModelType
from rigor.domain.validation import JsonObject, JsonValue


class AnalysisJobRow(Identified, Base):
    __tablename__ = "analysis_job"
    __table_args__ = (
        CheckConstraint("progress BETWEEN 0 AND 100", name="progress_range"),
        Index(None, "status", "started_at"),
    )

    document_version_id: Mapped[UUID] = parent("document_version.id", index=True)
    # Sin llave foránea: Procrastinate borra sus filas al terminar cada trabajo.
    queue_job_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    type: Mapped[JobType] = mapped_column(enum_type(JobType, "job_type"))
    status: Mapped[JobStatus] = mapped_column(enum_type(JobStatus, "job_status"))
    progress: Mapped[int]
    checkpoint: Mapped[JsonObject]
    error: Mapped[str | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class ExternalCacheRow(Identified, Base):
    __tablename__ = "external_cache"
    __table_args__ = (UniqueConstraint("provider", "query_key"),)

    provider: Mapped[str]
    query_key: Mapped[str]
    response: Mapped[JsonValue] = mapped_column(JSONB, nullable=False)
    fetched_at: Mapped[datetime]
    expires_at: Mapped[datetime] = mapped_column(index=True)


class ModelVersionRow(Identified, Base):
    __tablename__ = "model_version"
    __table_args__ = (UniqueConstraint("type", "name", "version"),)

    name: Mapped[str]
    type: Mapped[ModelType] = mapped_column(enum_type(ModelType, "model_type"))
    version: Mapped[str]
    path: Mapped[str | None]
    metrics: Mapped[JsonObject]
    is_active: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime]


class SettingRow(Base):
    __tablename__ = "setting"

    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[JsonValue] = mapped_column(JSONB, nullable=False)
