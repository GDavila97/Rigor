from dataclasses import dataclass
from uuid import UUID

from rigor.domain.errors import NotFoundError
from rigor.domain.jobs import AnalysisJob, JobType
from rigor.ports.job_queue import QueueName
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory

# El mismo mensaje si no existe o si es de otra persona: no revela cuál de las dos.
DOCUMENT_NOT_FOUND = "No existe el documento"


@dataclass(frozen=True, slots=True)
class EnqueueAnalysisJob:
    """El registro y el trabajo de la cola se crean en la misma transacción, o no se crean."""

    open_unit_of_work: UnitOfWorkFactory

    def __call__(
        self,
        *,
        document_version_id: UUID,
        owner_id: UUID,
        job_type: JobType,
        task: str,
        queue: QueueName,
    ) -> AnalysisJob:
        with self.open_unit_of_work() as work:
            if work.document_versions.find_owned(document_version_id, owner_id) is None:
                raise NotFoundError(DOCUMENT_NOT_FOUND)
            job = enqueue_job(work, document_version_id, job_type, task, queue)
            work.commit()
        return job


def enqueue_job(
    work: UnitOfWork, version_id: UUID, job_type: JobType, task: str, queue: QueueName
) -> AnalysisJob:
    job = AnalysisJob(document_version_id=version_id, type=job_type)
    work.analysis_jobs.add(job)
    job = job.linked_to(work.queue.enqueue(task, queue, job.id))
    work.analysis_jobs.update(job)
    return job
