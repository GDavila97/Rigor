from collections.abc import Callable
from dataclasses import dataclass, field

from authlib.common.errors import AuthlibBaseError
from authlib.common.security import generate_token
from authlib.integrations.httpx_client import OAuth2Client
from httpx2 import BaseTransport, HTTPError
from pydantic import BaseModel, StrictBool, TypeAdapter

from rigor.domain.accounts import ExternalProvider
from rigor.ports.identity_provider import (
    AuthorizationRequest,
    IdentityProviderError,
    ProviderIdentity,
)

TIMEOUT_SECONDS = 10
# RFC 7636: entre 43 y 128 caracteres.
CODE_VERIFIER_LENGTH = 64


@dataclass(frozen=True, slots=True)
class ProviderDefinition:
    provider: ExternalProvider
    authorize_url: str
    token_url: str
    scope: str
    read_identity: Callable[[OAuth2Client], ProviderIdentity]
    authorize_parameters: dict[str, str] = field(default_factory=dict)


class OAuthIdentityProvider:
    """El token del proveedor solo vive durante `identify`: nunca se guarda."""

    def __init__(
        self,
        definition: ProviderDefinition,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        transport: BaseTransport | None = None,
    ) -> None:
        self._definition = definition
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._transport = transport

    def start(self) -> AuthorizationRequest:
        code_verifier = generate_token(CODE_VERIFIER_LENGTH)
        with self._open_client() as client:
            url, state = client.create_authorization_url(
                self._definition.authorize_url,
                code_verifier=code_verifier,
                **self._definition.authorize_parameters,
            )
        return AuthorizationRequest(url=url, state=state, code_verifier=code_verifier)

    def identify(self, code: str, code_verifier: str) -> ProviderIdentity:
        try:
            with self._open_client() as client:
                client.fetch_token(
                    self._definition.token_url, code=code, code_verifier=code_verifier
                )
                return self._definition.read_identity(client)
        except (HTTPError, AuthlibBaseError, LookupError, ValueError) as error:
            # La respuesta del proveedor puede llevar datos personales o tokens.
            raise IdentityProviderError(type(error).__name__) from None

    def _open_client(self) -> OAuth2Client:
        return OAuth2Client(
            client_id=self._client_id,
            client_secret=self._client_secret,
            scope=self._definition.scope,
            redirect_uri=self._redirect_uri,
            code_challenge_method="S256",
            timeout=TIMEOUT_SECONDS,
            transport=self._transport,
        )


class _GoogleProfile(BaseModel):
    sub: str
    email: str
    email_verified: StrictBool = False
    name: str | None = None


class _GithubProfile(BaseModel):
    id: int
    name: str | None = None


class _GithubEmail(BaseModel):
    email: str
    primary: StrictBool
    verified: StrictBool


_GITHUB_EMAILS = TypeAdapter(list[_GithubEmail])


def _get(client: OAuth2Client, url: str) -> bytes:
    response = client.get(url, headers={"Accept": "application/json"})
    response.raise_for_status()
    return response.content


def _read_google_identity(client: OAuth2Client) -> ProviderIdentity:
    profile = _GoogleProfile.model_validate_json(
        _get(client, "https://openidconnect.googleapis.com/v1/userinfo")
    )
    return ProviderIdentity(
        provider=ExternalProvider.GOOGLE,
        provider_user_id=profile.sub,
        email=profile.email,
        email_verified=profile.email_verified,
        name=profile.name,
    )


def _read_github_identity(client: OAuth2Client) -> ProviderIdentity:
    profile = _GithubProfile.model_validate_json(_get(client, "https://api.github.com/user"))
    emails = _GITHUB_EMAILS.validate_json(_get(client, "https://api.github.com/user/emails"))
    primary = [email for email in emails if email.primary]
    if not primary:
        raise LookupError
    return ProviderIdentity(
        provider=ExternalProvider.GITHUB,
        provider_user_id=str(profile.id),
        email=primary[0].email,
        email_verified=primary[0].verified,
        name=profile.name,
    )


GOOGLE = ProviderDefinition(
    provider=ExternalProvider.GOOGLE,
    authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
    token_url="https://oauth2.googleapis.com/token",  # noqa: S106
    scope="openid email profile",
    read_identity=_read_google_identity,
    authorize_parameters={"prompt": "select_account"},
)
GITHUB = ProviderDefinition(
    provider=ExternalProvider.GITHUB,
    authorize_url="https://github.com/login/oauth/authorize",
    token_url="https://github.com/login/oauth/access_token",  # noqa: S106
    scope="read:user user:email",
    read_identity=_read_github_identity,
)
