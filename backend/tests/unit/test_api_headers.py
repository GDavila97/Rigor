import pytest
from fastapi import FastAPI

from rigor.api.main import create_app
from support.api import open_browser

WEB_ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture
def app(valid_environment: dict[str, str]) -> FastAPI:
    app = create_app()

    @app.get("/fallo")
    def fail() -> None:
        raise RuntimeError

    return app


@pytest.mark.parametrize("path", ["/health", "/projects", "/no-existe", "/fallo", "/auth/csrf"])
def test_every_response_is_protected(app: FastAPI, path: str) -> None:
    with open_browser(app) as browser:
        headers = browser.get(path).headers

    policy = headers["content-security-policy"]
    assert "default-src 'none'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "unsafe" not in policy
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert "camera=()" in headers["permissions-policy"]
    assert headers["cache-control"] == "no-store"
    assert headers["strict-transport-security"] == "max-age=31536000"


def test_hsts_is_not_sent_over_http(app: FastAPI) -> None:
    with open_browser(app) as browser:
        response = browser.get("http://testserver/health", headers={"x-forwarded-proto": "https"})

    assert "strict-transport-security" not in response.headers


def preflight(app: FastAPI, origin: str) -> dict[str, str]:
    with open_browser(app) as browser:
        response = browser.client.options(
            "/auth/login",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "x-csrf-token",
            },
        )
    return dict(response.headers)


def test_only_the_configured_web_can_call_the_api(app: FastAPI) -> None:
    allowed = preflight(app, WEB_ORIGIN)

    assert allowed["access-control-allow-origin"] == WEB_ORIGIN
    assert allowed["access-control-allow-credentials"] == "true"
    for origin in ("https://example.org", "null", "http://127.0.0.1:9999"):
        assert "access-control-allow-origin" not in preflight(app, origin)


def test_the_api_does_not_start_without_its_database(app: FastAPI) -> None:
    with (
        pytest.raises(RuntimeError, match="No se pudo consultar la base de datos"),
        open_browser(app) as browser,
        browser.client,
    ):
        pass
