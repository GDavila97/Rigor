from procrastinate import App, PsycopgConnector

from rigor.bootstrap import Container, build_extractors
from rigor.config import Settings
from rigor.ports.extractor import Extractors
from rigor.ports.file_storage import FileStorage
from rigor.ports.job_queue import QueueName
from rigor.workers.tasks import create_worker_app

# El reintento usa el reloj del equipo y la cola, el de PostgreSQL, que puede ir por detrás.
ALREADY_DUE = -60


def create_test_worker(
    settings: Settings,
    container: Container,
    storage: FileStorage | None = None,
    extractors: Extractors | None = None,
) -> App:
    connector = PsycopgConnector(
        conninfo=str(settings.database_url), kwargs={"options": "-c search_path=procrastinate"}
    )
    return create_worker_app(
        connector,
        container.open_unit_of_work,
        storage or container.storage,
        extractors or build_extractors(settings),
        retry_seconds=ALREADY_DUE,
    )


async def drain(app: App, queue: QueueName = QueueName.CPU) -> None:
    async with app.open_async():
        await app.run_worker_async(queues=[queue.value], wait=False, delete_jobs="always")
