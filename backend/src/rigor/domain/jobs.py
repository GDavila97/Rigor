from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import Self
from uuid import UUID, uuid4

from rigor.domain.errors import InvalidTransitionError
from rigor.domain.validation import JsonObject, require, require_timezone


class JobType(StrEnum):
    EXTRACTION = "extraction"
    RESOLUTION = "resolution"
    SOURCE_RETRIEVAL = "source_retrieval"
    VERIFICATION = "verification"
    EXPORT = "export"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


ACTIVE_STATUSES = frozenset({JobStatus.QUEUED, JobStatus.RUNNING})


@dataclass(frozen=True, slots=True, kw_only=True)
class Checkpoint:
    """Resultado de cada paso terminado, para reanudar sin repetirlo."""

    results: dict[str, JsonObject] = field(default_factory=dict)

    def includes(self, step: str) -> bool:
        return step in self.results

    def with_result(self, step: str, result: JsonObject) -> Self:
        return replace(self, results={**self.results, step: result})


@dataclass(frozen=True, slots=True, kw_only=True)
class AnalysisJob:
    id: UUID = field(default_factory=uuid4)
    document_version_id: UUID
    queue_job_id: int | None = None
    type: JobType
    status: JobStatus = JobStatus.QUEUED
    progress: int = 0
    checkpoint: Checkpoint = field(default_factory=Checkpoint)
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def __post_init__(self) -> None:
        require(0 <= self.progress <= 100, "progress", "debe estar entre 0 y 100")
        require_timezone("started_at", self.started_at)
        require_timezone("finished_at", self.finished_at)

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE_STATUSES

    def linked_to(self, queue_job_id: int) -> Self:
        return replace(self, queue_job_id=queue_job_id)

    def start(self, now: datetime) -> Self:
        # También parte de RUNNING: así se reanuda un trabajo cuyo worker se detuvo de golpe.
        self._require_active("iniciar")
        return replace(self, status=JobStatus.RUNNING, started_at=self.started_at or now)

    def save_step(self, step: str, result: JsonObject, progress: int) -> Self:
        self._require_active("avanzar")
        return replace(
            self, checkpoint=self.checkpoint.with_result(step, result), progress=progress
        )

    def complete(self, now: datetime) -> Self:
        self._require_active("terminar")
        return replace(self, status=JobStatus.COMPLETED, progress=100, error=None, finished_at=now)

    def requeue(self, error: str) -> Self:
        self._require_active("reintentar")
        return replace(self, status=JobStatus.QUEUED, error=error)

    def fail(self, error: str, now: datetime) -> Self:
        self._require_active("marcar con error")
        return replace(self, status=JobStatus.FAILED, error=error, finished_at=now)

    def cancel(self, now: datetime) -> Self:
        self._require_active("cancelar")
        return replace(self, status=JobStatus.CANCELLED, finished_at=now)

    def _require_active(self, action: str) -> None:
        if not self.is_active:
            raise InvalidTransitionError(f"No se puede {action} un trabajo que ya concluyó")
