from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import structlog

from rigor.domain.jobs import AnalysisJob, JobStatus
from rigor.domain.validation import JsonObject, utc_now
from rigor.ports.file_storage import FileStorage
from rigor.ports.unit_of_work import UnitOfWorkFactory

logger = structlog.get_logger(__name__)


class JobStoppedError(Exception):
    """El trabajo se canceló, ya terminó o se borró con su proyecto: no hay nada que hacer."""


class StepError(Exception):
    """Fallo previsto. `reason` es un código, sin datos; si es permanente no se reintenta."""

    def __init__(self, reason: str, *, is_permanent: bool) -> None:
        super().__init__(reason)
        self.reason = reason
        self.is_permanent = is_permanent


@dataclass(frozen=True, slots=True)
class StepContext:
    job: AnalysisJob
    # Se vacía entre intentos: lo que otro paso necesite va en la base o en el proyecto.
    directory: Path
    results: Mapping[str, JsonObject]


@dataclass(frozen=True, slots=True)
class Step:
    """Debe ser idempotente: se repite si el proceso cae antes de guardar el punto de control."""

    name: str
    run: Callable[[StepContext], JsonObject]


@dataclass(frozen=True, slots=True)
class JobRunner:
    open_unit_of_work: UnitOfWorkFactory
    storage: FileStorage

    def run(self, job_id: UUID, steps: Sequence[Step], *, final_attempt: bool) -> None:
        job = self._change(job_id, lambda current: current.start(utc_now()))
        try:
            with self.storage.job_directory(job_id) as directory:
                for number, step in enumerate(steps, start=1):
                    if job.checkpoint.includes(step.name):
                        continue
                    result = step.run(StepContext(job, directory, job.checkpoint.results))
                    job = self._save_step(job_id, step.name, result, number * 100 // len(steps))
                    logger.info("Paso terminado", job_id=str(job_id), step=step.name)
        except JobStoppedError:
            raise
        except StepError as error:
            final_attempt = final_attempt or error.is_permanent
            self.record_failure(job_id, error.reason, final_attempt=final_attempt)
            if error.is_permanent:
                raise JobStoppedError from None
            raise
        except Exception as error:
            self.record_failure(job_id, type(error).__name__, final_attempt=final_attempt)
            raise
        self._change(job_id, lambda current: current.complete(utc_now()))

    def record_failure(self, job_id: UUID, reason: str, *, final_attempt: bool) -> None:
        """`reason` es el tipo de error: su mensaje podría llevar texto del documento."""

        def apply(job: AnalysisJob) -> AnalysisJob:
            return job.fail(reason, utc_now()) if final_attempt else job.requeue(reason)

        self._change(job_id, apply)

    def _save_step(self, job_id: UUID, step: str, result: JsonObject, progress: int) -> AnalysisJob:
        return self._change(job_id, lambda current: current.save_step(step, result, progress))

    def _change(self, job_id: UUID, change: Callable[[AnalysisJob], AnalysisJob]) -> AnalysisJob:
        with self.open_unit_of_work() as work:
            current = work.analysis_jobs.lock(job_id)
            if current is None or not current.is_active:
                raise JobStoppedError
            job = change(current)
            work.analysis_jobs.update(job)
            if job.status is JobStatus.FAILED and (
                version := work.document_versions.lock(job.document_version_id)
            ):
                work.document_versions.update(version.failed())
            work.commit()
        return job
