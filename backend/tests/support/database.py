import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from alembic.config import Config
from psycopg import sql
from pydantic import PostgresDsn
from sqlalchemy.engine import URL, make_url

REPOSITORY = Path(__file__).parents[3]
ROLES_SCRIPT = REPOSITORY / "infra" / "postgres" / "init-roles.sh"
MIGRATIONS_ROLE = "rigor_migrations"
APP_ROLE = "rigor_app"
READONLY_ROLE = "rigor_readonly"
TEST_PASSWORD = "integration-tests-only"
# Marca los roles creados aquí, para no cambiar las contraseñas de una instalación real.
ROLE_COMMENT = "Creado por las pruebas de integración de Rigor"


@dataclass(frozen=True, slots=True)
class TestDatabase:
    __test__ = False

    admin: URL

    def url(self, role: str) -> PostgresDsn:
        role_url = self.admin.set(username=role, password=TEST_PASSWORD)
        return PostgresDsn(role_url.render_as_string(hide_password=False))

    def connect(self, role: str) -> psycopg.Connection:
        return psycopg.connect(str(self.url(role)), autocommit=True)


@contextmanager
def temporary_database(server_url: str) -> Iterator[TestDatabase]:
    server = make_url(server_url)
    admin = server.set(drivername="postgresql", database=f"rigor_test_{uuid4().hex[:8]}")
    name = sql.Identifier(str(admin.database))
    with psycopg.connect(server_url, autocommit=True) as connection:
        _require_disposable_roles(connection)
        connection.execute(sql.SQL("CREATE DATABASE {}").format(name))
        try:
            create_roles(admin)
            for role in (MIGRATIONS_ROLE, APP_ROLE, READONLY_ROLE):
                connection.execute(
                    sql.SQL("COMMENT ON ROLE {} IS {}").format(sql.Identifier(role), ROLE_COMMENT)
                )
            yield TestDatabase(admin)
        finally:
            connection.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(name))


def create_roles(admin: URL, app_password: str = TEST_PASSWORD) -> None:
    environment = {
        "PATH": os.environ["PATH"],
        "PGHOST": str(admin.host),
        "PGPORT": str(admin.port or 5432),
        "PGPASSWORD": str(admin.password),
        "POSTGRES_USER": str(admin.username),
        "POSTGRES_DB": str(admin.database),
        "RIGOR_MIGRATIONS_PASSWORD": TEST_PASSWORD,
        "RIGOR_APP_PASSWORD": app_password,
        "RIGOR_READONLY_PASSWORD": TEST_PASSWORD,
    }
    subprocess.run([str(ROLES_SCRIPT)], env=environment, check=True, capture_output=True)  # noqa: S603


def alembic_config() -> Config:
    return Config(toml_file=str(REPOSITORY / "pyproject.toml"))


def _require_disposable_roles(connection: psycopg.Connection) -> None:
    foreign = connection.execute(
        "SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)"
        " AND shobj_description(oid, 'pg_authid') IS DISTINCT FROM %s",
        ([MIGRATIONS_ROLE, APP_ROLE, READONLY_ROLE], ROLE_COMMENT),
    ).fetchall()
    if foreign:
        pytest.fail(
            "El servidor de TEST_DATABASE_URL ya tiene los roles de una instalación de Rigor."
            " Las pruebas cambiarían sus contraseñas: hace falta un servidor aparte."
        )
