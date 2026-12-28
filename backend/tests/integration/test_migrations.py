from collections.abc import Iterator

import procrastinate.schema
import pytest
from alembic import command

from support.database import (
    MIGRATIONS_ROLE,
    REPOSITORY,
    TestDatabase,
    alembic_config,
    temporary_database,
)

pytestmark = pytest.mark.integration

OBJECTS = """
    SELECT 'relation', n.nspname, c.relname::text FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
    UNION ALL
    SELECT 'type', n.nspname, t.typname::text FROM pg_type t
    JOIN pg_namespace n ON n.oid = t.typnamespace
    WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
    UNION ALL
    SELECT 'function', n.nspname, p.oid::regprocedure::text FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
    UNION ALL
    SELECT 'schema', nspname, coalesce(nspacl::text, '') FROM pg_namespace WHERE nspname !~ '^pg_'
    UNION ALL
    SELECT 'default privileges', '', defaclacl::text FROM pg_default_acl
"""

EXISTING_DOCUMENTS = """
    WITH owner AS (
        INSERT INTO user_account (id, name, email, role, created_at)
        VALUES (gen_random_uuid(), 'Persona', 'persona@example.org', 'admin', now()) RETURNING id
    ), project AS (
        INSERT INTO project (id, name, owner_id, status, created_at, updated_at)
        SELECT gen_random_uuid(), 'Tesis', id, 'active', now(), now() FROM owner RETURNING id
    ), version AS (
        INSERT INTO document_version (
            id, project_id, number, file_name, format, sha256, file_path, analysis_level, status,
            created_at
        )
        SELECT gen_random_uuid(), id, number, 'tesis.pdf', 'pdf', repeat('0', 64), 'p/d.pdf',
            'standard', 'uploaded', now()
        FROM project, generate_series(1, 2) AS number RETURNING id, number
    )
    INSERT INTO reference (id, document_version_id, key, data_source, authors, type)
    SELECT gen_random_uuid(), version.id, entry.key, 'document', '[]', 'article'
    FROM version JOIN (VALUES (1, 'b'), (1, 'a'), (2, 'a')) AS entry (number, key) USING (number)
"""
NUMBERED_REFERENCES = """
    SELECT version.number, reference.key, reference.position
    FROM reference JOIN document_version AS version ON version.id = document_version_id
    ORDER BY version.number, reference.position
"""


@pytest.fixture
def empty_database(server_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestDatabase]:
    with temporary_database(server_url) as database:
        monkeypatch.setenv("MIGRATIONS_DATABASE_URL", str(database.url(MIGRATIONS_ROLE)))
        yield database


def list_objects(database: TestDatabase) -> set[tuple[object, ...]]:
    with database.connect(MIGRATIONS_ROLE) as connection:
        rows = connection.execute(OBJECTS).fetchall()
    # Alembic conserva su tabla de versiones, vacía, al bajar por completo.
    return {row for row in rows if "alembic_version" not in str(row[2])}


def test_upgrade_and_downgrade_leave_no_trace(empty_database: TestDatabase) -> None:
    before = list_objects(empty_database)

    command.upgrade(alembic_config(), "head")
    after_upgrade = list_objects(empty_database)
    command.downgrade(alembic_config(), "base")

    assert ("relation", "public", "project") in after_upgrade
    assert ("relation", "eval", "eval_run") in after_upgrade
    assert list_objects(empty_database) == before

    command.upgrade(alembic_config(), "head")
    assert list_objects(empty_database) == after_upgrade


def test_existing_references_are_numbered_and_survive_the_downgrade(
    empty_database: TestDatabase,
) -> None:
    command.upgrade(alembic_config(), "0003")
    with empty_database.connect(MIGRATIONS_ROLE) as connection:
        connection.execute(EXISTING_DOCUMENTS)

    command.upgrade(alembic_config(), "0004")
    with empty_database.connect(MIGRATIONS_ROLE) as connection:
        numbered = connection.execute(NUMBERED_REFERENCES).fetchall()
        connection.execute("UPDATE reference SET data_source = 'user' WHERE key = 'a'")
    command.downgrade(alembic_config(), "0003")

    assert numbered == [(1, "a", 1), (1, "b", 2), (2, "a", 1)]
    with empty_database.connect(MIGRATIONS_ROLE) as connection:
        sources = connection.execute("SELECT DISTINCT data_source::text FROM reference").fetchall()
    assert sources == [("document",)]


def test_models_match_the_migrations(
    migrated_database: TestDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MIGRATIONS_DATABASE_URL", str(migrated_database.url(MIGRATIONS_ROLE)))

    command.check(alembic_config())


def test_queue_schema_matches_the_installed_library() -> None:
    """Si falla tras actualizar Procrastinate, falta una migración con sus cambios de esquema."""
    applied = REPOSITORY / "backend" / "migrations" / "sql" / "procrastinate_3.12.0.sql"

    assert applied.read_text() == procrastinate.schema.SchemaManager.get_schema()
