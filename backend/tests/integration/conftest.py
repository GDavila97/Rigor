import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from fastapi import FastAPI
from psycopg import sql
from pydantic import SecretStr

from rigor.adapters.postgres.tables import Base
from rigor.api.main import create_app
from rigor.bootstrap import Container, build_container
from rigor.config import Settings
from rigor.domain.accounts import UserAccount, UserRole
from rigor.domain.operations import ModelVersion
from support.accounts import Accounts
from support.api import Browser, open_browser
from support.database import APP_ROLE, MIGRATIONS_ROLE, TestDatabase, alembic_config
from support.database import temporary_database as create_temporary_database
from support.factories import make_model, make_user


@pytest.fixture(scope="session")
def server_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    if os.environ.get("CI"):
        pytest.fail("TEST_DATABASE_URL es obligatoria en el CI")
    pytest.skip("TEST_DATABASE_URL no está definida")


@pytest.fixture(scope="session")
def migrated_database(server_url: str) -> Iterator[TestDatabase]:
    with (
        create_temporary_database(server_url) as database,
        pytest.MonkeyPatch.context() as environment,
    ):
        environment.setenv("MIGRATIONS_DATABASE_URL", str(database.url(MIGRATIONS_ROLE)))
        command.upgrade(alembic_config(), "head")
        yield database


@pytest.fixture
def database(migrated_database: TestDatabase) -> Iterator[TestDatabase]:
    yield migrated_database
    tables = [
        sql.Identifier(table.schema or "public", table.name)
        for table in Base.metadata.sorted_tables
    ]
    tables += [
        sql.Identifier("procrastinate", name)
        for name in ("procrastinate_jobs", "procrastinate_workers")
    ]
    with migrated_database.connect(MIGRATIONS_ROLE) as connection:
        connection.execute(sql.SQL("TRUNCATE {} CASCADE").format(sql.SQL(", ").join(tables)))


@pytest.fixture
def settings(database: TestDatabase, tmp_path: Path) -> Settings:
    return Settings(
        secret_key=SecretStr("test-only-0123456789-abcdefghijklmnop"),
        database_url=database.url(APP_ROLE),
        data_dir=tmp_path,
    )


@pytest.fixture
def container(settings: Settings) -> Iterator[Container]:
    container = build_container(settings)
    yield container
    container.close()


@pytest.fixture
def user(container: Container) -> UserAccount:
    user = make_user()
    with container.open_unit_of_work() as work:
        work.users.add(user)
        work.commit()
    return user


@pytest.fixture
def model(container: Container) -> ModelVersion:
    model = make_model()
    with container.open_unit_of_work() as work:
        work.model_versions.add(model)
        work.commit()
    return model


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def browser(app: FastAPI) -> Iterator[Browser]:
    with open_browser(app) as browser:
        yield browser


@pytest.fixture
def accounts(container: Container) -> Accounts:
    return Accounts(container)


@pytest.fixture
def admin(accounts: Accounts) -> UserAccount:
    return accounts.create("admin@example.org", UserRole.ADMIN)


@pytest.fixture
def member(accounts: Accounts) -> UserAccount:
    return accounts.create("miembro@example.org", UserRole.MEMBER)
