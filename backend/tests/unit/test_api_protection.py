"""Toda ruta es privada salvo las de esta lista, y toda petición que modifica datos lleva CSRF."""

import re
from uuid import uuid4

import pytest
from fastapi import FastAPI

from rigor.api.main import create_app
from support.api import open_browser

PUBLIC_OPERATIONS = {
    "GET /health",
    "GET /auth/options",
    "GET /auth/csrf",
    "POST /auth/setup",
    "POST /auth/login",
    "POST /auth/invitations/lookup",
    "POST /auth/invitations/accept",
    "POST /auth/password-reset",
    "POST /auth/oauth/{provider}",
    "GET /auth/oauth/{provider}/callback",
}


@pytest.fixture
def app(valid_environment: dict[str, str]) -> FastAPI:
    return create_app()


def operations(app: FastAPI) -> set[str]:
    return {
        f"{method.upper()} {path}"
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    }


def statuses(app: FastAPI, names: set[str]) -> dict[str, int]:
    result = {}
    for name in names:
        method, path = name.split()
        path = path.replace("{provider}", "google")
        with open_browser(app) as browser:
            response = browser.client.request(method, re.sub(r"\{\w+\}", str(uuid4()), path))
        result[name] = response.status_code
    return result


def test_every_private_route_requires_a_session(app: FastAPI) -> None:
    private = operations(app) - PUBLIC_OPERATIONS

    assert {"POST /projects", "GET /admin/users", "POST /auth/logout"} <= private
    assert set(statuses(app, private).values()) == {401}


def test_every_public_change_requires_the_csrf_token(app: FastAPI) -> None:
    changes = {name for name in PUBLIC_OPERATIONS if name.startswith("POST")}

    assert operations(app) >= PUBLIC_OPERATIONS
    assert set(statuses(app, changes).values()) == {403}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_the_api_does_not_publish_its_description(app: FastAPI, path: str) -> None:
    with open_browser(app) as browser:
        assert browser.get(path).status_code == 404
