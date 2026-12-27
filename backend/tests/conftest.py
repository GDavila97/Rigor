from pathlib import Path

import pytest

from rigor.config import Settings

VALID_ENVIRONMENT = {
    "SECRET_KEY": "test-only-0123456789-abcdefghijklmnop",
    "DATABASE_URL": "postgresql://rigor:test-only-password@127.0.0.1:5432/rigor",
}
OPTIONAL_VARIABLES = tuple(
    name.upper() for name in Settings.model_fields if name.upper() not in VALID_ENVIRONMENT
)


@pytest.fixture
def valid_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, str]:
    for name in OPTIONAL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    environment = {**VALID_ENVIRONMENT, "DATA_DIR": str(tmp_path)}
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    return environment
