from dataclasses import dataclass
from uuid import UUID

from rigor.domain.errors import NotFoundError
from rigor.domain.jobs import AnalysisJob, JobType
from rigor.ports.job_queue import QueueName
from rigor.ports.unit_of_work import UnitOfWorkFactory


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
            if not work.document_versions.is_owned(document_version_id, owner_id):
                raise NotFoundError("No existe la versión del documento")
            job = AnalysisJob(document_version_id=document_version_id, type=job_type)
            work.analysis_jobs.add(job)
            job = job.linked_to(work.queue.enqueue(task, queue, job.id))
            work.analysis_jobs.update(job)
            work.commit()
        return job
