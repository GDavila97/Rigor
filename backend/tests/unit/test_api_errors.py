from collections.abc import Iterator

import pytest

from rigor.api.main import create_app
from rigor.domain.errors import ConflictError
from support.api import Browser, open_browser

SECRET = "texto del documento"


@pytest.fixture
def browser(valid_environment: dict[str, str]) -> Iterator[Browser]:
    app = create_app()

    @app.get("/fallo")
    def fail() -> None:
        raise RuntimeError(SECRET)

    @app.get("/conflicto")
    def conflict() -> None:
        raise ConflictError("El proyecto tiene un análisis en curso")

    with open_browser(app) as browser:
        yield browser


def test_unexpected_errors_reveal_nothing(
    browser: Browser, capsys: pytest.CaptureFixture[str]
) -> None:
    response = browser.get("/fallo")

    assert response.status_code == 500
    assert response.json() == {"message": "Ocurrió un error interno", "fields": []}
    assert SECRET not in capsys.readouterr().out


def test_domain_errors_have_their_own_status(browser: Browser) -> None:
    response = browser.get("/conflicto")

    assert response.status_code == 409
    assert response.json()["message"] == "El proyecto tiene un análisis en curso"


def test_invalid_requests_do_not_echo_the_values(browser: Browser) -> None:
    response = browser.post("/auth/login", {"email": 7, "extra": SECRET})

    assert response.status_code == 422
    assert SECRET not in response.text
    assert response.json()["fields"] == [
        {"field": "email", "message": "debe ser texto"},
        {"field": "password", "message": "es obligatorio"},
        {"field": "extra", "message": "no se reconoce"},
    ]


def test_malformed_json(browser: Browser) -> None:
    response = browser.client.post(
        "/auth/login", content=b"{", headers={"content-type": "application/json"}
    )

    assert response.status_code == 422
    assert response.json()["fields"][0]["message"] == "no es JSON válido"


def test_missing_body(browser: Browser) -> None:
    assert browser.post("/auth/login").json()["fields"] == [
        {"field": "body", "message": "es obligatorio"}
    ]


def test_unknown_addresses_and_methods_answer_in_spanish(browser: Browser) -> None:
    not_found = browser.get("/no-existe")
    not_allowed = browser.client.put("/health")

    assert (not_found.status_code, not_found.json()["message"]) == (
        404,
        "No se encontró lo solicitado",
    )
    assert (not_allowed.status_code, not_allowed.json()["message"]) == (
        405,
        "Operación no permitida en esta dirección",
    )
    assert not_allowed.headers["allow"] == "GET"
