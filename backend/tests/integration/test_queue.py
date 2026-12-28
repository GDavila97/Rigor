import asyncio
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from io import BufferedReader, BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from procrastinate import App, PsycopgConnector
from sqlalchemy import text

from rigor.adapters.disk.file_storage import DiskFileStorage
from rigor.application.analysis_jobs import EnqueueAnalysisJob
from rigor.application.projects import CreateDocumentVersion, CreateProject
from rigor.bootstrap import Container
from rigor.config import Settings
from rigor.domain.accounts import UserAccount
from rigor.domain.errors import NotFoundError
from rigor.domain.jobs import AnalysisJob, JobStatus, JobType
from rigor.domain.projects import AnalysisLevel, DocumentFormat, DocumentVersion
from rigor.domain.validation import JsonObject
from rigor.domain.values import StoragePath
from rigor.pipeline.file_check import FILE_CHECK_TASK, build_file_check_steps
from rigor.pipeline.runner import JobRunner, JobStoppedError, Step, StepContext
from rigor.ports.job_queue import QueueName
from rigor.workers.__main__ import run_worker
from rigor.workers.tasks import MAX_RETRIES, RECOVERY_TASK, WORKER_STOPPED, create_worker_app

pytestmark = pytest.mark.integration

SAVED_BEFORE_CRASH = "0" * 64
# El reintento usa el reloj del equipo y la cola, el de PostgreSQL, que puede ir por detrás.
ALREADY_DUE = -60


class ObservedStorage(DiskFileStorage):
    """Falla las primeras lecturas que se le pidan y registra cuántas coinciden en el tiempo."""

    def __init__(self, root: Path, failures: int = 0, seconds: float = 0) -> None:
        super().__init__(root)
        self.failures = failures
        self.seconds = seconds
        self.reads = 0
        self.simultaneous = 0
        self._active = 0
        self._lock = threading.Lock()

    def open(self, path: StoragePath) -> BufferedReader:
        with self._lock:
            self.reads += 1
            self._active += 1
            self.simultaneous = max(self.simultaneous, self._active)
            fails = self.reads <= self.failures
        time.sleep(self.seconds)
        with self._lock:
            self._active -= 1
        if fails:
            raise OSError
        return super().open(path)


@dataclass(slots=True)
class RecordedSteps:
    executed: list[str] = field(default_factory=list)
    failing: set[str] = field(default_factory=set)

    def build(self, *names: str) -> Sequence[Step]:
        return [Step(name, self._run(name)) for name in names]

    def _run(self, name: str) -> Callable[[StepContext], JsonObject]:
        def run(context: StepContext) -> JsonObject:
            self.executed.append(name)
            (context.directory / f"{name}.tmp").write_text("parcial")
            if name in self.failing:
                raise OSError
            return {"previous": len(context.results)}

        return run


@pytest.fixture
def version(container: Container, user: UserAccount) -> DocumentVersion:
    project = CreateProject(container.open_unit_of_work)(
        name="Tesis", description=None, owner_id=user.id
    )
    return CreateDocumentVersion(container.open_unit_of_work, container.storage)(
        project_id=project.id,
        owner_id=user.id,
        file_name="tesis.pdf",
        document_format=DocumentFormat.PDF,
        analysis_level=AnalysisLevel.BASIC,
        content=BytesIO(b"documento"),
    )


def enqueue(
    container: Container, version: DocumentVersion, queue: QueueName = QueueName.CPU
) -> AnalysisJob:
    with container.open_unit_of_work() as work:
        [owner] = work.users.list_all()
    return EnqueueAnalysisJob(container.open_unit_of_work)(
        document_version_id=version.id,
        owner_id=owner.id,
        job_type=JobType.VERIFICATION,
        task=FILE_CHECK_TASK,
        queue=queue,
    )


def read_job(container: Container, job_id: UUID) -> AnalysisJob:
    with container.open_unit_of_work() as work:
        job = work.analysis_jobs.get(job_id)
    assert job is not None
    return job


def queue_size(container: Container) -> int:
    # Solo análisis: la tarea periódica de recuperación se encola sola cada minuto.
    with container.engine.connect() as connection:
        query = text("SELECT count(*) FROM procrastinate_jobs WHERE task_name = :task")
        return connection.scalar(query, {"task": FILE_CHECK_TASK}) or 0


def create_app(settings: Settings, container: Container, storage: DiskFileStorage) -> App:
    connector = PsycopgConnector(
        conninfo=str(settings.database_url), kwargs={"options": "-c search_path=procrastinate"}
    )
    return create_worker_app(
        connector, container.open_unit_of_work, storage, retry_seconds=ALREADY_DUE
    )


async def drain(app: App, queue: QueueName) -> None:
    async with app.open_async():
        await app.run_worker_async(queues=[queue.value], wait=False, delete_jobs="always")


def test_the_worker_completes_a_job(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    job = enqueue(container, version)
    assert job.queue_job_id is not None

    asyncio.run(run_worker(settings, QueueName.CPU, wait=False))

    finished = read_job(container, job.id)
    assert (finished.status, finished.progress) == (JobStatus.COMPLETED, 100)
    assert finished.checkpoint.results["compare"] == {"unchanged": True}
    assert queue_size(container) == 0


def test_a_failed_job_is_retried_from_its_checkpoint(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    job = enqueue(container, version)
    storage = ObservedStorage(settings.data_dir, failures=2)

    asyncio.run(drain(create_app(settings, container, storage), QueueName.CPU))

    finished = read_job(container, job.id)
    assert finished.status is JobStatus.COMPLETED
    assert finished.error is None
    assert storage.reads == 3


def test_a_job_that_keeps_failing_ends_with_an_error(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    job = enqueue(container, version)
    storage = ObservedStorage(settings.data_dir, failures=100)

    asyncio.run(drain(create_app(settings, container, storage), QueueName.CPU))

    finished = read_job(container, job.id)
    assert (finished.status, finished.error) == (JobStatus.FAILED, "OSError")
    assert finished.checkpoint.includes("read_record")
    assert storage.reads == MAX_RETRIES + 1
    assert queue_size(container) == 0


def test_resuming_does_not_repeat_finished_steps(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    job = enqueue(container, version)
    runner = JobRunner(container.open_unit_of_work, container.storage)
    recorded = RecordedSteps(failing={"second"})
    steps = recorded.build("first", "second", "third")

    with pytest.raises(OSError):  # noqa: PT011
        runner.run(job.id, steps, final_attempt=False)
    interrupted = read_job(container, job.id)
    recorded.failing.clear()
    runner.run(job.id, steps, final_attempt=False)

    assert (interrupted.status, interrupted.progress) == (JobStatus.QUEUED, 33)
    assert recorded.executed == ["first", "second", "second", "third"]
    finished = read_job(container, job.id)
    assert finished.status is JobStatus.COMPLETED
    assert finished.checkpoint.results["third"] == {"previous": 2}
    assert list((settings.data_dir / "tmp").iterdir()) == []


def test_a_job_whose_project_was_deleted_stops(container: Container) -> None:
    runner = JobRunner(container.open_unit_of_work, container.storage)

    with pytest.raises(JobStoppedError):
        runner.run(uuid4(), [], final_attempt=False)


def test_a_job_cancelled_halfway_stops_without_failing(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    job = enqueue(container, version)

    class CancellingStorage(ObservedStorage):
        def open(self, path: StoragePath) -> BufferedReader:
            with container.open_unit_of_work() as work:
                current = work.analysis_jobs.lock(job.id)
                assert current is not None
                assert current.started_at is not None
                work.analysis_jobs.update(current.cancel(current.started_at))
                work.commit()
            return super().open(path)

    asyncio.run(
        drain(create_app(settings, container, CancellingStorage(settings.data_dir)), QueueName.CPU)
    )

    assert read_job(container, job.id).status is JobStatus.CANCELLED
    assert queue_size(container) == 0


def test_the_job_is_queued_only_if_the_transaction_commits(
    container: Container, version: DocumentVersion
) -> None:
    with container.open_unit_of_work() as work:
        work.queue.enqueue(FILE_CHECK_TASK, QueueName.CPU, uuid4())

    with pytest.raises(NotFoundError):
        EnqueueAnalysisJob(container.open_unit_of_work)(
            document_version_id=version.id,
            owner_id=uuid4(),
            job_type=JobType.EXPORT,
            task=FILE_CHECK_TASK,
            queue=QueueName.CPU,
        )

    assert queue_size(container) == 0


def test_each_worker_only_takes_its_queue(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    job = enqueue(container, version, QueueName.GPU)

    asyncio.run(run_worker(settings, QueueName.CPU, wait=False))
    assert read_job(container, job.id).status is JobStatus.QUEUED

    asyncio.run(run_worker(settings, QueueName.GPU, wait=False))
    assert read_job(container, job.id).status is JobStatus.COMPLETED


def test_the_gpu_runs_one_job_at_a_time_even_with_two_workers(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    jobs = [enqueue(container, version, QueueName.GPU) for _ in range(4)]
    storage = ObservedStorage(settings.data_dir, seconds=0.1)

    async def run_two_workers() -> None:
        workers = [create_app(settings, container, storage) for _ in range(2)]
        await asyncio.gather(*(drain(worker, QueueName.GPU) for worker in workers))

    asyncio.run(run_two_workers())

    assert {read_job(container, job.id).status for job in jobs} == {JobStatus.COMPLETED}
    assert storage.simultaneous == 1


def simulate_crash(container: Container, job: AnalysisJob, attempts: int) -> None:
    """Deja el trabajo como si su worker se hubiera detenido hace una hora, tras un paso."""
    with container.open_unit_of_work() as work:
        version = work.document_versions.get(job.document_version_id)
        assert version is not None
        saved: JsonObject = {"path": version.file_path.value, "sha256": SAVED_BEFORE_CRASH}
        started = job.start(version.created_at)
        work.analysis_jobs.update(started.save_step("read_record", saved, progress=33))
        work.commit()
    with container.engine.begin() as connection:
        worker_id = connection.scalar(
            text(
                "INSERT INTO procrastinate_workers (last_heartbeat)"
                " VALUES (now() - interval '1 hour') RETURNING id"
            )
        )
        connection.execute(
            text(
                "UPDATE procrastinate_jobs"
                " SET status = 'doing', worker_id = :worker_id, attempts = :attempts"
            ),
            {"worker_id": worker_id, "attempts": attempts},
        )


async def recover(app: App) -> None:
    async with app.open_async():
        await app.tasks[RECOVERY_TASK].defer_async(timestamp=0)
        for _ in range(2):
            await app.run_worker_async(
                queues=[QueueName.CPU.value], wait=False, delete_jobs="always"
            )


def test_a_job_resumes_after_its_worker_crashes(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    job = enqueue(container, version)
    simulate_crash(container, job, attempts=0)
    interrupted = read_job(container, job.id)
    app = create_app(settings, container, DiskFileStorage(settings.data_dir))

    asyncio.run(recover(app))

    assert interrupted.status is JobStatus.RUNNING
    finished = read_job(container, job.id)
    assert finished.status is JobStatus.COMPLETED
    # Repetir el primer paso habría reemplazado este hash por el verdadero.
    assert finished.checkpoint.results["read_record"]["sha256"] == SAVED_BEFORE_CRASH
    assert finished.checkpoint.results["compare"] == {"unchanged": False}


def test_a_job_that_keeps_stopping_its_worker_is_abandoned(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    job = enqueue(container, version)
    simulate_crash(container, job, attempts=MAX_RETRIES)

    asyncio.run(recover(create_app(settings, container, DiskFileStorage(settings.data_dir))))

    finished = read_job(container, job.id)
    assert (finished.status, finished.error) == (JobStatus.FAILED, WORKER_STOPPED)
    assert queue_size(container) == 0


def test_recovery_also_clears_jobs_without_an_analysis(
    settings: Settings, container: Container, version: DocumentVersion
) -> None:
    job = enqueue(container, version)
    simulate_crash(container, job, attempts=MAX_RETRIES)
    with container.open_unit_of_work() as work:
        work.projects.delete(version.project_id)
        work.commit()
    with container.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO procrastinate_jobs (queue_name, task_name, status, attempts)"
                " VALUES ('cpu', :task, 'doing', :attempts)"
            ),
            {"task": FILE_CHECK_TASK, "attempts": MAX_RETRIES},
        )
    assert queue_size(container) == 2

    asyncio.run(recover(create_app(settings, container, DiskFileStorage(settings.data_dir))))

    assert queue_size(container) == 0


def test_the_file_check_needs_its_document(container: Container, tmp_path: Path) -> None:
    steps = build_file_check_steps(container.open_unit_of_work, container.storage)
    orphan = AnalysisJob(document_version_id=uuid4(), type=JobType.VERIFICATION)

    with pytest.raises(NotFoundError):
        steps[0].run(StepContext(job=orphan, directory=tmp_path, results={}))
