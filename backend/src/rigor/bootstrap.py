"""Une los puertos con sus adaptadores. Lo comparten la API y los workers."""

from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from rigor.adapters.disk.file_storage import DiskFileStorage
from rigor.adapters.postgres.engine import SEARCH_PATH_WITH_QUEUE, create_database_engine
from rigor.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rigor.adapters.procrastinate.job_queue import ProcrastinateJobQueue
from rigor.config import Settings
from rigor.ports.file_storage import FileStorage
from rigor.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class Container:
    engine: Engine
    storage: FileStorage

    def open_unit_of_work(self) -> UnitOfWork:
        return PostgresUnitOfWork(sessionmaker(self.engine), ProcrastinateJobQueue)

    def close(self) -> None:
        self.engine.dispose()


def build_container(settings: Settings) -> Container:
    return Container(
        engine=create_database_engine(settings.database_url, SEARCH_PATH_WITH_QUEUE),
        storage=DiskFileStorage(settings.data_dir),
    )
