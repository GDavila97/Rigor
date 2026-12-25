import pytest
from fastapi.testclient import TestClient

from rigor.api.main import create_app
from rigor.config import ConfigurationError


@pytest.mark.usefixtures("valid_environment")
def test_health_reports_ok() -> None:
    response = TestClient(create_app()).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.usefixtures("valid_environment")
def test_app_does_not_start_with_an_unsafe_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRET_KEY", "short-key")

    with pytest.raises(ConfigurationError, match="SECRET_KEY"):
        create_app()
