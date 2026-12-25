import os

import psycopg
import pytest

pytestmark = pytest.mark.integration


@pytest.fixture
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    if os.environ.get("CI"):
        pytest.fail("TEST_DATABASE_URL is required in CI")
    pytest.skip("TEST_DATABASE_URL is not set")


def test_connects_to_postgres(database_url: str) -> None:
    with psycopg.connect(database_url, connect_timeout=5) as connection:
        row = connection.execute("SELECT 1").fetchone()

    assert row == (1,)
