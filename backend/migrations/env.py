from alembic import context

from rigor.adapters.postgres.engine import create_database_engine
from rigor.adapters.postgres.tables import Base
from rigor.adapters.postgres.tables.evaluation import EVAL_SCHEMA
from rigor.config import load_migration_settings
from rigor.logs import configure_logging


def include_name(name: str | None, type_: str, _parents: object) -> bool:
    return type_ != "schema" or name in {None, EVAL_SCHEMA}


def run_migrations() -> None:
    engine = create_database_engine(load_migration_settings().migrations_database_url)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_schemas=True,
            include_name=include_name,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


# Solo existe al ejecutar el comando alembic, no al llamarlo desde las pruebas.
if context.config.cmd_opts is not None:
    configure_logging("INFO")

run_migrations()
