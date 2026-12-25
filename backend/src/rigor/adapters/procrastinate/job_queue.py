from collections.abc import Callable
from typing import Any
from uuid import UUID

from procrastinate import SyncPsycopgConnector
from procrastinate.jobs import LockMode
from procrastinate.manager import JobManager
from procrastinate.tasks import configure_task
from psycopg import Connection

from rigor.ports.job_queue import QueueName

# El candado limita la GPU a un trabajo aunque haya más de un worker-gpu en marcha.
# En modo mutex, un reintento programado para después no detiene a los demás.
QUEUE_LOCKS = {QueueName.CPU: None, QueueName.GPU: "gpu"}


class ProcrastinateJobQueue:
    """Usa la conexión de quien llama: el trabajo se encola solo si su transacción se confirma."""

    def __init__(self, get_connection: Callable[[], Connection[Any]]) -> None:
        self._get_connection = get_connection
        self._manager = JobManager(SyncPsycopgConnector())

    def enqueue(self, task: str, queue: QueueName, job_id: UUID) -> int:
        return configure_task(
            name=task,
            job_manager=self._manager,
            queue=queue.value,
            lock=QUEUE_LOCKS[queue],
            lock_mode=LockMode.MUTEX,
            connection=self._get_connection(),
        ).defer(job_id=str(job_id))

    def withdraw(self, queue_job_id: int) -> None:
        self._manager.cancel_job_by_id(
            queue_job_id, delete_job=True, connection=self._get_connection()
        )
