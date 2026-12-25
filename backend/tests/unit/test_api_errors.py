from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from rigor.api.main import create_app
from rigor.domain.errors import ConflictError

SECRET = "texto del documento"


@pytest.fixture
def client(valid_environment: dict[str, str]) -> Iterator[TestClient]:
    app = create_app()

    @app.get("/fallo")
    def fail() -> None:
        raise RuntimeError(SECRET)

    @app.get("/conflicto")
    def conflict() -> None:
        raise ConflictError("El proyecto tiene un análisis en curso")

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def test_unexpected_errors_reveal_nothing(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    response = client.get("/fallo")

    assert response.status_code == 500
    assert response.json() == {"message": "Ocurrió un error interno", "fields": []}
    assert SECRET not in capsys.readouterr().out


def test_domain_errors_have_their_own_status(client: TestClient) -> None:
    response = client.get("/conflicto")

    assert response.status_code == 409
    assert response.json()["message"] == "El proyecto tiene un análisis en curso"


def test_invalid_requests_do_not_echo_the_values(client: TestClient) -> None:
    response = client.post("/projects", json={"name": 7, "owner_id": SECRET, "extra": SECRET})

    assert response.status_code == 422
    assert SECRET not in response.text
    assert response.json()["fields"] == [
        {"field": "name", "message": "debe ser texto"},
        {"field": "owner_id", "message": "debe ser un identificador válido"},
        {"field": "extra", "message": "no se reconoce"},
    ]


def test_malformed_json(client: TestClient) -> None:
    response = client.post("/projects", content=b"{", headers={"content-type": "application/json"})

    assert response.status_code == 422
    assert response.json()["fields"][0]["message"] == "no es JSON válido"


def test_missing_body(client: TestClient) -> None:
    assert client.post("/projects").json()["fields"] == [
        {"field": "body", "message": "es obligatorio"}
    ]


def test_unknown_addresses_and_methods_answer_in_spanish(client: TestClient) -> None:
    not_found = client.get("/no-existe")
    not_allowed = client.put("/projects")

    assert (not_found.status_code, not_found.json()["message"]) == (
        404,
        "No se encontró lo solicitado",
    )
    assert (not_allowed.status_code, not_allowed.json()["message"]) == (
        405,
        "Operación no permitida en esta dirección",
    )
    assert "GET" in not_allowed.headers["allow"] or "POST" in not_allowed.headers["allow"]
