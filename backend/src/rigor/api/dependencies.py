import hmac
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.exceptions import RequestValidationError

from rigor.api.cookies import CSRF_COOKIE, SESSION_COOKIE
from rigor.api.network import client_address
from rigor.api.rate_limit import RateLimiter
from rigor.api.signing import Signer
from rigor.application.access.sessions import Access, Authenticate, Client
from rigor.bootstrap import AccessServices, Container
from rigor.config import Settings
from rigor.domain.accounts import UserRole
from rigor.domain.errors import ForbiddenError, UnauthenticatedError

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_HEADER = "X-CSRF-Token"


@dataclass(frozen=True, slots=True)
class ApiContext:
    settings: Settings
    container: Container
    services: AccessServices
    csrf: Signer
    oauth: Signer
    rate_limiter: RateLimiter


def get_context(request: Request) -> ApiContext:
    context: ApiContext = request.app.state.context
    return context


Context = Annotated[ApiContext, Depends(get_context)]


def get_client(request: Request, context: Context) -> Client:
    return Client(
        ip=client_address(request, context.settings.trusted_proxies),
        user_agent=request.headers.get("user-agent"),
    )


RequestClient = Annotated[Client, Depends(get_client)]


def limit_requests(client: RequestClient, context: Context) -> None:
    context.rate_limiter.count(client.ip)


def require_session(request: Request, context: Context) -> Access:
    token = request.cookies.get(SESSION_COOKIE)
    authenticate = Authenticate(
        context.container.open_unit_of_work, context.settings.session_idle_limit
    )
    access = authenticate(token) if token else None
    if access is None:
        raise UnauthenticatedError
    return access


CurrentAccess = Annotated[Access, Depends(require_session)]


def require_admin(access: CurrentAccess) -> None:
    if access.user.role is not UserRole.ADMIN:
        raise ForbiddenError("Solo un administrador puede hacer esto")


def csrf_token(context: ApiContext, cookies: dict[str, str]) -> str | None:
    """El token depende de la sesión o, sin ella, de una cookie propia."""
    if session := cookies.get(SESSION_COOKIE):
        return context.csrf.digest(f"session:{session}")
    if anonymous := cookies.get(CSRF_COOKIE):
        return context.csrf.digest(f"anonymous:{anonymous}")
    return None


def require_csrf(request: Request, context: Context) -> None:
    if request.method in SAFE_METHODS:
        return
    expected = csrf_token(context, request.cookies)
    received = request.headers.get(CSRF_HEADER, "")
    if expected is None or not hmac.compare_digest(expected.encode(), received.encode()):
        raise ForbiddenError("Falta el token de la petición o no es válido")


def reject_query_parameters(request: Request) -> None:
    unknown: Sequence[str] = sorted(set(request.query_params))
    if unknown:
        raise RequestValidationError(
            [{"type": "extra_forbidden", "loc": ("query", name)} for name in unknown]
        )
