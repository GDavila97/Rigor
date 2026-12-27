import subprocess

import psycopg
import pytest
from psycopg import sql

from rigor.adapters.postgres.tables import Base
from support.database import (
    APP_ROLE,
    MIGRATIONS_ROLE,
    READONLY_ROLE,
    TestDatabase,
    create_roles,
)

pytestmark = pytest.mark.integration

INSERT_SETTING = "INSERT INTO setting (key, value) VALUES ('theme', '\"dark\"')"
RESTRICTED = {
    "user_account",
    "external_identity",
    "invitation",
    "session",
    "password_reset",
    "login_throttle",
    "setting",
}


def test_no_role_is_privileged(database: TestDatabase) -> None:
    with database.connect(APP_ROLE) as connection:
        rows = connection.execute(
            "SELECT rolname FROM pg_roles WHERE rolname LIKE 'rigor\\_%'"
            " AND NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)"
        ).fetchall()

    assert {name for (name,) in rows} == {MIGRATIONS_ROLE, APP_ROLE, READONLY_ROLE}


def test_app_reads_and_writes_data(database: TestDatabase) -> None:
    with database.connect(APP_ROLE) as connection:
        connection.execute(INSERT_SETTING)
        connection.execute("UPDATE setting SET value = '\"light\"'")
        assert connection.execute("SELECT value FROM setting").fetchone() == ("light",)
        connection.execute("DELETE FROM setting")


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE intruder (id int)",
        "CREATE TABLE eval.intruder (id int)",
        "CREATE SCHEMA intruder",
        "CREATE TEMPORARY TABLE intruder (id int)",
        "DROP TABLE setting",
        "ALTER TABLE setting ADD COLUMN extra text",
        "TRUNCATE setting",
        "CREATE ROLE intruder",
        "UPDATE alembic_version SET version_num = '0'",
    ],
)
@pytest.mark.parametrize("role", [APP_ROLE, READONLY_ROLE])
def test_only_migrations_change_the_schema(
    database: TestDatabase, role: str, statement: str
) -> None:
    with (
        database.connect(role) as connection,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        connection.execute(statement)


@pytest.mark.parametrize(
    "statement",
    [
        INSERT_SETTING,
        "INSERT INTO shared_file SELECT * FROM shared_file",
        "UPDATE project SET name = 'otro'",
        "DELETE FROM project",
        "DELETE FROM eval.eval_dataset",
        "SELECT * FROM procrastinate.procrastinate_jobs",
    ],
)
def test_readonly_cannot_write(database: TestDatabase, statement: str) -> None:
    with (
        database.connect(READONLY_ROLE) as connection,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        connection.execute(statement)


def test_readonly_reads_everything_but_accounts_and_settings(database: TestDatabase) -> None:
    denied = set()
    with database.connect(READONLY_ROLE) as connection:
        for table in Base.metadata.sorted_tables:
            name = sql.Identifier(table.schema or "public", table.name)
            try:
                connection.execute(sql.SQL("SELECT FROM {}").format(name))
            except psycopg.errors.InsufficientPrivilege:
                denied.add(table.name)

    assert denied == RESTRICTED


def test_roles_script_rejects_a_short_password(database: TestDatabase) -> None:
    with pytest.raises(subprocess.CalledProcessError) as error:
        create_roles(database.admin, app_password="corta")

    assert b"RIGOR_APP_PASSWORD" in error.value.stderr
    assert b"corta" not in error.value.stderr
