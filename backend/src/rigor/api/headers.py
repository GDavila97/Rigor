from collections.abc import Sequence

from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from rigor.api.network import arrived_over_https
from rigor.config import IPNetwork

# La API solo entrega datos: ninguna respuesta debe cargar ni ejecutar nada.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": (
        "camera=(), display-capture=(), geolocation=(), microphone=(), payment=(), usb=()"
    ),
    "Cache-Control": "no-store",
}
STRICT_TRANSPORT_SECURITY = "max-age=31536000"


def apply_security_headers(
    headers: MutableHeaders, connection: HTTPConnection, trusted: Sequence[IPNetwork]
) -> None:
    headers.update(SECURITY_HEADERS)
    if arrived_over_https(connection, trusted):
        headers["Strict-Transport-Security"] = STRICT_TRANSPORT_SECURITY


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, trusted: Sequence[IPNetwork]) -> None:
        self._app = app
        self._trusted = trusted

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                apply_security_headers(headers, HTTPConnection(scope), self._trusted)
            await send(message)

        await self._app(scope, receive, send_with_headers)
