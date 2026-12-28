import asyncio
from collections.abc import Mapping, Sequence
from uuid import UUID

import structlog
from procrastinate import App, JobContext, RetryStrategy
from procrastinate.connector import BaseConnector
from procrastinate.jobs import Job, Status

from rigor.application.extraction import EXTRACTION_TASK
from rigor.pipeline.extraction import build_extraction_steps
from rigor.pipeline.file_check import FILE_CHECK_TASK, build_file_check_steps
from rigor.pipeline.runner import JobRunner, JobStoppedError, Step
from rigor.ports.extractor import Extractors
from rigor.ports.file_storage import FileStorage
from rigor.ports.job_queue import QueueName
from rigor.ports.unit_of_work import UnitOfWorkFactory

MAX_RETRIES = 3
FIRST_RETRY_SECONDS = 5
RECOVERY_SCHEDULE = "* * * * *"
RECOVERY_TASK = "recover_stalled_jobs"
WORKER_STOPPED = "WorkerStopped"

logger = structlog.get_logger(__name__)


def create_worker_app(
    connector: BaseConnector,
    open_unit_of_work: UnitOfWorkFactory,
    storage: FileStorage,
    extractors: Extractors,
    *,
    retry_seconds: int = FIRST_RETRY_SECONDS,
) -> App:
    app = App(connector=connector)
    runner = JobRunner(open_unit_of_work, storage)
    retry = RetryStrategy(max_attempts=MAX_RETRIES, linear_wait=retry_seconds, wait=retry_seconds)
    pipelines: Mapping[str, Sequence[Step]] = {
        EXTRACTION_TASK: build_extraction_steps(open_unit_of_work, storage, extractors),
        FILE_CHECK_TASK: build_file_check_steps(open_unit_of_work, storage),
    }
    for name, steps in pipelines.items():
        _register_pipeline(app, runner, name, steps, retry)
    _register_recovery(app, runner)
    return app


def _register_pipeline(
    app: App, runner: JobRunner, name: str, steps: Sequence[Step], retry: RetryStrategy
) -> None:
    @app.task(name=name, retry=retry, pass_context=True)
    def run_pipeline(context: JobContext, *, job_id: str) -> None:
        try:
            runner.run(UUID(job_id), steps, final_attempt=context.job.attempts >= MAX_RETRIES)
        except JobStoppedError:
            logger.info("Trabajo detenido", job_id=job_id)


def _register_recovery(app: App, runner: JobRunner) -> None:
    @app.periodic(cron=RECOVERY_SCHEDULE)
    @app.task(name=RECOVERY_TASK, queue=QueueName.CPU.value, queueing_lock=RECOVERY_TASK)
    async def recover_stalled_jobs(timestamp: int) -> None:
        """Devuelve a la cola los trabajos cuyo worker se detuvo de golpe."""
        for job in await app.job_manager.get_stalled_jobs():
            if job.attempts < MAX_RETRIES:
                await app.job_manager.retry_job(job)
                continue
            # Un trabajo que tumba al worker una y otra vez no debe bloquear la cola.
            await asyncio.to_thread(_give_up, runner, job)
            await app.job_manager.finish_job(job, status=Status.FAILED, delete_job=True)


def _give_up(runner: JobRunner, job: Job) -> None:
    job_id = job.task_kwargs.get("job_id")
    if job_id is None:
        return
    try:
        runner.record_failure(UUID(str(job_id)), WORKER_STOPPED, final_attempt=True)
    except JobStoppedError:
        logger.info("Trabajo detenido", job_id=job_id)
