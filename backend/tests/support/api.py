from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response

from rigor.api.cookies import SESSION_COOKIE
from rigor.api.dependencies import CSRF_HEADER

# Las cookies Secure solo viajan por https.
BASE_URL = "https://testserver"
SOCKET_ADDRESS = "192.0.2.10"
PASSWORD = "caballo correcto grapa"
OTHER_PASSWORD = "ventana azul bicicleta"


class Browser:
    """Un navegador: conserva sus cookies y añade el token CSRF a lo que modifica datos."""

    def __init__(self, client: TestClient) -> None:
        self.client = client

    @property
    def session_token(self) -> str | None:
        return self.client.cookies.get(SESSION_COOKIE)

    def csrf(self) -> dict[str, str]:
        return {CSRF_HEADER: self.client.get("/auth/csrf").json()["csrf_token"]}

    def get(self, path: str, **options: Any) -> Response:  # noqa: ANN401
        return self.client.get(path, **options)

    def send(self, method: str, path: str, data: object = None) -> Response:
        return self.client.request(method, path, json=data, headers=self.csrf())

    def post(self, path: str, data: object = None) -> Response:
        return self.send("POST", path, data)

    def log_in(self, email: str, password: str = PASSWORD) -> Response:
        return self.post("/auth/login", {"email": email, "password": password})


@contextmanager
def open_browser(app: FastAPI, address: str = SOCKET_ADDRESS) -> Iterator[Browser]:
    client = TestClient(
        app, base_url=BASE_URL, raise_server_exceptions=False, client=(address, 50_000)
    )
    yield Browser(client)
