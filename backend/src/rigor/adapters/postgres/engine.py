from pydantic import PostgresDsn
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url

DEFAULT_SEARCH_PATH = "public"
# Las funciones de Procrastinate nombran sus tablas sin esquema.
SEARCH_PATH_WITH_QUEUE = "public,procrastinate"


def create_database_engine(url: PostgresDsn, search_path: str = DEFAULT_SEARCH_PATH) -> Engine:
    return create_engine(
        make_url(str(url)).set(drivername="postgresql+psycopg"),
        connect_args={"options": f"-c search_path={search_path}"},
        pool_pre_ping=True,
        # Los parámetros de una consulta pueden llevar texto del documento.
        hide_parameters=True,
    )
