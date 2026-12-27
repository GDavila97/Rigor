"""Rutas públicas para entrar: primer arranque, inicio de sesión, invitaciones y proveedores."""

import hmac
import secrets
from datetime import datetime
from http import HTTPStatus
from urllib.parse import urlencode

import structlog
from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, SecretStr

from rigor.api.cookies import (
    CSRF_COOKIE,
    OAUTH_COOKIE,
    SESSION_COOKIE,
    delete_cookie,
    set_csrf_cookie,
    set_oauth_cookie,
    set_session_cookie,
)
from rigor.api.dependencies import ApiContext, Context, RequestClient, csrf_token
from rigor.api.schemas import CurrentSessionOutput, InputModel, UserOutput
from rigor.application.access.external_login import ExternalLoginRejectedError, LogInWithProvider
from rigor.application.access.invitations import AcceptInvitation, ReadInvitation
from rigor.application.access.passwords import ResetPassword
from rigor.application.access.sessions import Client, LogIn, OpenedSession
from rigor.application.access.setup import IsSetupPending, SetUpAdministrator
from rigor.domain.accounts import ExternalProvider, UserRole
from rigor.domain.errors import NotFoundError
from rigor.ports.identity_provider import IdentityProvider, IdentityProviderError

OAUTH_COOKIE_SECONDS = 600
OAUTH_FAILED = "failed"

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["access"])


class AccessOptions(BaseModel):
    setup_required: bool
    providers: list[ExternalProvider]


class CsrfOutput(BaseModel):
    csrf_token: str


class SetupInput(InputModel):
    code: SecretStr
    name: str
    email: str
    password: SecretStr


class LoginInput(InputModel):
    email: str
    password: SecretStr


class TokenInput(InputModel):
    token: SecretStr


class InvitationPreview(BaseModel):
    email: str
    role: UserRole
    expires_at: datetime


class AcceptInvitationInput(TokenInput):
    name: str
    password: SecretStr


class ResetPasswordInput(TokenInput):
    password: SecretStr


class AuthorizationOutput(BaseModel):
    authorization_url: str = Field(description="Dirección del proveedor a la que debe ir la web")


@router.get("/options")
def read_access_options(context: Context) -> AccessOptions:
    return AccessOptions(
        setup_required=IsSetupPending(context.container.open_unit_of_work)(),
        providers=sorted(context.services.identity_providers),
    )


@router.get("/csrf")
def read_csrf_token(request: Request, response: Response, context: Context) -> CsrfOutput:
    token = csrf_token(context, request.cookies)
    if token is None:
        value = secrets.token_urlsafe(32)
        set_csrf_cookie(response, value)
        token = context.csrf.digest(f"anonymous:{value}")
    return CsrfOutput(csrf_token=token)


@router.post("/setup", status_code=HTTPStatus.CREATED)
def set_up_administrator(
    data: SetupInput, response: Response, context: Context, client: RequestClient
) -> CurrentSessionOutput:
    set_up = SetUpAdministrator(
        context.container.open_unit_of_work,
        context.services.passwords,
        context.settings.session_lifetime,
    )
    opened = set_up(
        code=data.code.get_secret_value(),
        name=data.name,
        email=data.email,
        password=data.password.get_secret_value(),
        client=client,
    )
    return _start_session(response, context, opened)


@router.post("/login")
def log_in(
    data: LoginInput,
    request: Request,
    response: Response,
    context: Context,
    client: RequestClient,
) -> CurrentSessionOutput:
    log_in_with_password = LogIn(
        context.container.open_unit_of_work,
        context.services.credentials,
        context.settings.session_idle_limit,
        context.settings.session_lifetime,
    )
    opened = log_in_with_password(
        email=data.email,
        password=data.password.get_secret_value(),
        client=client,
        previous_token=request.cookies.get(SESSION_COOKIE),
    )
    return _start_session(response, context, opened)


@router.post("/invitations/lookup")
def read_invitation(data: TokenInput, context: Context) -> InvitationPreview:
    invitation = ReadInvitation(context.container.open_unit_of_work)(data.token.get_secret_value())
    return InvitationPreview(
        email=invitation.email.value, role=invitation.role, expires_at=invitation.expires_at
    )


@router.post("/invitations/accept", status_code=HTTPStatus.CREATED)
def accept_invitation(
    data: AcceptInvitationInput, response: Response, context: Context, client: RequestClient
) -> CurrentSessionOutput:
    accept = AcceptInvitation(
        context.container.open_unit_of_work,
        context.services.passwords,
        context.settings.session_lifetime,
    )
    opened = accept(
        token=data.token.get_secret_value(),
        name=data.name,
        password=data.password.get_secret_value(),
        client=client,
    )
    return _start_session(response, context, opened)


@router.post("/password-reset", status_code=HTTPStatus.NO_CONTENT)
def reset_password(data: ResetPasswordInput, context: Context) -> None:
    ResetPassword(context.container.open_unit_of_work, context.services.password_replacement)(
        token=data.token.get_secret_value(), password=data.password.get_secret_value()
    )


@router.post("/oauth/{provider}")
def start_external_login(
    provider: ExternalProvider, response: Response, context: Context
) -> AuthorizationOutput:
    authorization = _identity_provider(context, provider).start()
    transaction = {
        "provider": provider.value,
        "state": authorization.state,
        "code_verifier": authorization.code_verifier,
    }
    set_oauth_cookie(
        response, context.oauth.dump(transaction, OAUTH_COOKIE_SECONDS), OAUTH_COOKIE_SECONDS
    )
    return AuthorizationOutput(authorization_url=authorization.url)


@router.get("/oauth/{provider}/callback", response_class=RedirectResponse)
def finish_external_login(
    provider: ExternalProvider,
    request: Request,
    context: Context,
    client: RequestClient,
    code: str = "",
    state: str = "",
) -> RedirectResponse:
    identity_provider = _identity_provider(context, provider)
    transaction = context.oauth.load(request.cookies.get(OAUTH_COOKIE, ""))
    valid = (
        transaction is not None
        and transaction["provider"] == provider.value
        and hmac.compare_digest(transaction["state"].encode(), state.encode())
    )
    if transaction is None or not valid or not code:
        return _redirect_with_error(context, OAUTH_FAILED)
    try:
        opened = _log_in_with_provider(
            context, identity_provider, code, transaction["code_verifier"], client, request
        )
    except ExternalLoginRejectedError as error:
        return _redirect_with_error(context, error.reason.value)
    except IdentityProviderError:
        logger.warning("El proveedor de identidad no completó el inicio de sesión")
        return _redirect_with_error(context, OAUTH_FAILED)
    response = _redirect(f"{context.settings.web_origin}/")
    _set_session(response, opened)
    return response


def _log_in_with_provider(
    context: ApiContext,
    provider: IdentityProvider,
    code: str,
    code_verifier: str,
    client: Client,
    request: Request,
) -> OpenedSession:
    log_in_external = LogInWithProvider(
        context.container.open_unit_of_work, context.settings.session_lifetime
    )
    return log_in_external(
        provider.identify(code, code_verifier),
        client,
        previous_token=request.cookies.get(SESSION_COOKIE),
    )


def _identity_provider(context: ApiContext, provider: ExternalProvider) -> IdentityProvider:
    identity_provider = context.services.identity_providers.get(provider)
    if identity_provider is None:
        raise NotFoundError("Ese proveedor no está activo")
    return identity_provider


def _start_session(
    response: Response, context: ApiContext, opened: OpenedSession
) -> CurrentSessionOutput:
    _set_session(response, opened)
    return CurrentSessionOutput(
        user=UserOutput.of(opened.user),
        csrf_token=context.csrf.digest(f"session:{opened.token}"),
    )


def _set_session(response: Response, opened: OpenedSession) -> None:
    set_session_cookie(response, opened.token, opened.session.expires_at)
    delete_cookie(response, CSRF_COOKIE)


def _redirect_with_error(context: ApiContext, reason: str) -> RedirectResponse:
    return _redirect(f"{context.settings.web_origin}/login?{urlencode({'error': reason})}")


def _redirect(url: str) -> RedirectResponse:
    response = RedirectResponse(url, status_code=HTTPStatus.SEE_OTHER)
    delete_cookie(response, OAUTH_COOKIE)
    return response
