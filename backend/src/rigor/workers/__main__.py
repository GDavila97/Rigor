"""Arranque de un worker: `python -m rigor.workers cpu` o `python -m rigor.workers gpu`."""

import argparse
import asyncio
from collections.abc import Sequence

from procrastinate import PsycopgConnector

from rigor.bootstrap import build_container, build_extractors
from rigor.config import Settings, load_settings
from rigor.logs import configure_logging
from rigor.monitoring import configure_monitoring
from rigor.ports.job_queue import QueueName
from rigor.workers.tasks import create_worker_app

# En cpu, el segundo lugar permite recuperar trabajos detenidos mientras corre uno largo.
CONCURRENCY = {QueueName.CPU: 2, QueueName.GPU: 1}


async def run_worker(settings: Settings, queue: QueueName, *, wait: bool = True) -> None:
    container = build_container(settings)
    connector = PsycopgConnector(
        conninfo=str(settings.database_url),
        kwargs={"options": "-c search_path=procrastinate"},
    )
    app = create_worker_app(
        connector, container.open_unit_of_work, container.storage, build_extractors(settings)
    )
    try:
        async with app.open_async():
            await app.run_worker_async(
                queues=[queue.value],
                name=f"worker-{queue.value}",
                concurrency=CONCURRENCY[queue],
                # El estado de cada análisis vive en analysis_job, no en la cola.
                delete_jobs="always",
                wait=wait,
            )
    finally:
        container.close()


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="rigor.workers", description="Worker de Rigor")
    parser.add_argument("queue", type=QueueName, choices=list(QueueName), help="cola que atiende")
    queue = parser.parse_args(arguments).queue
    settings = load_settings()
    configure_logging(settings.log_level)
    configure_monitoring(settings.sentry_dsn)
    asyncio.run(run_worker(settings, queue))


if __name__ == "__main__":
    main()
