from enum import StrEnum
from typing import Protocol
from uuid import UUID


class QueueName(StrEnum):
    CPU = "cpu"
    GPU = "gpu"


class JobQueue(Protocol):
    def enqueue(self, task: str, queue: QueueName, job_id: UUID) -> int:
        """Encola la tarea en la transacción actual y devuelve su id en la cola."""
        ...

    def withdraw(self, queue_job_id: int) -> None:
        """Retira un trabajo que aún no empieza. No interrumpe uno en curso."""
        ...
