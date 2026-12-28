from datetime import datetime
from typing import cast
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from rigor.adapters.postgres.tables.operations import (
    AnalysisJobRow,
    ExternalCacheRow,
    ModelVersionRow,
    SettingRow,
)
from rigor.adapters.postgres.tables.projects import DocumentVersionRow
from rigor.domain.jobs import ACTIVE_STATUSES, AnalysisJob, Checkpoint, JobType
from rigor.domain.operations import ExternalCacheEntry, ModelType, ModelVersion, Setting
from rigor.domain.validation import JsonObject


class PostgresAnalysisJobRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, job: AnalysisJob) -> None:
        self._session.add(
            AnalysisJobRow(
                id=job.id,
                document_version_id=job.document_version_id,
                queue_job_id=job.queue_job_id,
                type=job.type,
                status=job.status,
                progress=job.progress,
                checkpoint=_from_checkpoint(job.checkpoint),
                error=job.error,
                started_at=job.started_at,
                finished_at=job.finished_at,
            )
        )
        self._session.flush()

    def get(self, job_id: UUID) -> AnalysisJob | None:
        row = self._session.get(AnalysisJobRow, job_id)
        return _to_job(row) if row else None

    def lock(self, job_id: UUID) -> AnalysisJob | None:
        row = self._session.get(
            AnalysisJobRow, job_id, with_for_update=True, populate_existing=True
        )
        return _to_job(row) if row else None

    def update(self, job: AnalysisJob) -> None:
        row = self._session.get_one(AnalysisJobRow, job.id)
        row.queue_job_id = job.queue_job_id
        row.status = job.status
        row.progress = job.progress
        row.checkpoint = _from_checkpoint(job.checkpoint)
        row.error = job.error
        row.started_at = job.started_at
        row.finished_at = job.finished_at
        self._session.flush()

    def find_latest(self, version_id: UUID, job_type: JobType) -> AnalysisJob | None:
        row = self._session.scalar(
            select(AnalysisJobRow)
            .where(
                AnalysisJobRow.document_version_id == version_id, AnalysisJobRow.type == job_type
            )
            .order_by(AnalysisJobRow.queue_job_id.desc().nulls_last())
            .limit(1)
        )
        return _to_job(row) if row else None

    def list_active_by_project(self, project_id: UUID) -> list[AnalysisJob]:
        rows = self._session.scalars(
            select(AnalysisJobRow)
            .join(DocumentVersionRow, DocumentVersionRow.id == AnalysisJobRow.document_version_id)
            .where(
                DocumentVersionRow.project_id == project_id,
                AnalysisJobRow.status.in_(ACTIVE_STATUSES),
            )
            .order_by(AnalysisJobRow.id)
            .with_for_update(of=AnalysisJobRow)
        )
        return [_to_job(row) for row in rows]


class PostgresExternalCacheRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def save(self, entry: ExternalCacheEntry) -> None:
        content = {
            "response": entry.response,
            "fetched_at": entry.fetched_at,
            "expires_at": entry.expires_at,
        }
        self._session.execute(
            insert(ExternalCacheRow)
            .values(id=entry.id, provider=entry.provider, query_key=entry.query_key, **content)
            .on_conflict_do_update(
                index_elements=[ExternalCacheRow.provider, ExternalCacheRow.query_key],
                set_=content,
            )
        )

    def find(self, provider: str, query_key: str, now: datetime) -> ExternalCacheEntry | None:
        row = self._session.scalar(
            select(ExternalCacheRow).where(
                ExternalCacheRow.provider == provider,
                ExternalCacheRow.query_key == query_key,
                ExternalCacheRow.expires_at > now,
            )
        )
        if row is None:
            return None
        return ExternalCacheEntry(
            id=row.id,
            provider=row.provider,
            query_key=row.query_key,
            response=row.response,
            fetched_at=row.fetched_at,
            expires_at=row.expires_at,
        )


class PostgresModelVersionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, model: ModelVersion) -> None:
        self._session.add(
            ModelVersionRow(
                id=model.id,
                name=model.name,
                type=model.type,
                version=model.version,
                path=model.path,
                metrics=model.metrics,
                is_active=model.is_active,
                created_at=model.created_at,
            )
        )
        self._session.flush()

    def get(self, model_id: UUID) -> ModelVersion | None:
        row = self._session.get(ModelVersionRow, model_id)
        return _to_model_version(row) if row else None

    def list_active(self, model_type: ModelType) -> list[ModelVersion]:
        rows = self._session.scalars(
            select(ModelVersionRow)
            .where(ModelVersionRow.type == model_type, ModelVersionRow.is_active)
            .order_by(ModelVersionRow.created_at, ModelVersionRow.id)
        )
        return [_to_model_version(row) for row in rows]


class PostgresSettingRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def save(self, setting: Setting) -> None:
        self._session.execute(
            insert(SettingRow)
            .values(key=setting.key, value=setting.value)
            .on_conflict_do_update(index_elements=[SettingRow.key], set_={"value": setting.value})
        )

    def get(self, key: str) -> Setting | None:
        row = self._session.get(SettingRow, key, populate_existing=True)
        return Setting(key=row.key, value=row.value) if row else None

    def delete(self, key: str) -> None:
        self._session.execute(delete(SettingRow).where(SettingRow.key == key))


def _from_checkpoint(checkpoint: Checkpoint) -> JsonObject:
    return {"results": dict(checkpoint.results)}


def _to_checkpoint(value: JsonObject) -> Checkpoint:
    return Checkpoint(results=cast("dict[str, JsonObject]", value["results"]))


def _to_job(row: AnalysisJobRow) -> AnalysisJob:
    return AnalysisJob(
        id=row.id,
        document_version_id=row.document_version_id,
        queue_job_id=row.queue_job_id,
        type=row.type,
        status=row.status,
        progress=row.progress,
        checkpoint=_to_checkpoint(row.checkpoint),
        error=row.error,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


def _to_model_version(row: ModelVersionRow) -> ModelVersion:
    return ModelVersion(
        id=row.id,
        name=row.name,
        type=row.type,
        version=row.version,
        path=row.path,
        metrics=row.metrics,
        is_active=row.is_active,
        created_at=row.created_at,
    )
