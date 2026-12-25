"""Las rutas de proyectos no tienen protección hasta que exista autenticación.

Estas pruebas pasan mientras no la haya. En cuanto aparezca, exigen que toda ruta que no sea
pública rechace a quien no haya iniciado sesión.
"""

import re
from importlib.util import find_spec

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from rigor.api.main import create_app

PUBLIC_PATHS = {"/health"}
AUTHENTICATION_MODULES = ("rigor.api.auth", "rigor.api.security")
AUTHENTICATION_PATH = re.compile(r"/(auth|login|sessions?|setup|invitations?)(/|$)")


def has_authentication(app: FastAPI) -> bool:
    return any(find_spec(module) for module in AUTHENTICATION_MODULES) or any(
        AUTHENTICATION_PATH.search(path) for path in app.openapi()["paths"]
    )


def unprotected_operations(app: FastAPI) -> list[str]:
    client = TestClient(app, raise_server_exceptions=False)
    return [
        f"{method.upper()} {path}"
        for path, operations in app.openapi()["paths"].items()
        if path not in PUBLIC_PATHS and not AUTHENTICATION_PATH.search(path)
        for method in operations
        if client.request(method, path).status_code != 401
    ]


@pytest.mark.pending_auth
@pytest.mark.usefixtures("valid_environment")
def test_every_private_route_is_protected_once_authentication_exists() -> None:
    app = create_app()

    if has_authentication(app):
        assert unprotected_operations(app) == []


@pytest.mark.usefixtures("valid_environment")
def test_the_check_would_detect_unprotected_routes() -> None:
    app = create_app()

    @app.post("/auth/login")
    def login() -> None: ...

    assert has_authentication(app)
    assert unprotected_operations(app) == ["POST /projects", "GET /projects"]
