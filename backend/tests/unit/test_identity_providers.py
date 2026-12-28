import base64
import hashlib
from collections.abc import Mapping
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx2 import MockTransport, Request, Response

from rigor.adapters.oauth.providers import (
    GITHUB,
    GOOGLE,
    OAuthIdentityProvider,
    ProviderDefinition,
)
from rigor.domain.accounts import ExternalProvider
from rigor.ports.identity_provider import IdentityProviderError, ProviderIdentity

REDIRECT_URI = "http://127.0.0.1:8000/auth/oauth/google/callback"
GOOGLE_PROFILE = {
    "sub": "109",
    "email": "invitada@example.org",
    "email_verified": True,
    "name": "Invitada",
}
GITHUB_EMAILS = [
    {"email": "otra@example.org", "primary": False, "verified": True},
    {"email": "invitada@example.org", "primary": True, "verified": True},
]


class FakeProvider:
    def __init__(self, responses: Mapping[str, object], status: int = 200) -> None:
        self.responses = {"/token": {"access_token": "token-ajeno"}, **responses}
        self.status = status
        self.requests: list[Request] = []

    def __call__(self, request: Request) -> Response:
        self.requests.append(request)
        path = "/token" if request.method == "POST" else request.url.path
        body = {"token_type": "Bearer"} if path == "/token" else {}
        content = self.responses[path]
        if isinstance(content, dict):
            content = {**body, **content}
        return Response(self.status, json=content)

    def connect(self, definition: ProviderDefinition) -> OAuthIdentityProvider:
        return OAuthIdentityProvider(
            definition,
            client_id="cliente",
            client_secret="secreto-de-prueba",
            redirect_uri=REDIRECT_URI,
            transport=MockTransport(self),
        )


def google(profile: object, status: int = 200) -> FakeProvider:
    return FakeProvider({"/v1/userinfo": profile}, status)


def github(emails: object) -> FakeProvider:
    profile = {"id": 7, "name": None, "email": "publico@example.org"}
    return FakeProvider({"/user": profile, "/user/emails": emails})


@pytest.mark.parametrize("definition", [GOOGLE, GITHUB])
def test_the_request_uses_state_and_pkce(definition: ProviderDefinition) -> None:
    request = FakeProvider({}).connect(definition).start()

    query = {name: values[0] for name, values in parse_qs(urlsplit(request.url).query).items()}
    digest = hashlib.sha256(request.code_verifier.encode()).digest()
    assert request.url.startswith(definition.authorize_url)
    assert query["state"] == request.state
    assert query["code_challenge_method"] == "S256"
    assert query["code_challenge"] == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    assert query["redirect_uri"] == REDIRECT_URI
    assert request.code_verifier not in request.url
    assert "secreto-de-prueba" not in request.url


def test_each_request_is_different() -> None:
    provider = FakeProvider({}).connect(GOOGLE)
    first, second = provider.start(), provider.start()

    assert first.state != second.state
    assert first.code_verifier != second.code_verifier


def test_reads_the_google_identity() -> None:
    provider = google(GOOGLE_PROFILE)

    identity = provider.connect(GOOGLE).identify("codigo", "verificador")

    assert identity == ProviderIdentity(
        provider=ExternalProvider.GOOGLE,
        provider_user_id="109",
        email="invitada@example.org",
        email_verified=True,
        name="Invitada",
    )
    exchange = parse_qs(provider.requests[0].content.decode())
    assert exchange["code_verifier"] == ["verificador"]
    assert exchange["redirect_uri"] == [REDIRECT_URI]
    assert provider.requests[1].headers["authorization"] == "Bearer token-ajeno"


def test_reads_the_primary_github_email_and_not_the_public_one() -> None:
    identity = github(GITHUB_EMAILS).connect(GITHUB).identify("codigo", "verificador")

    assert identity.provider_user_id == "7"
    assert identity.email == "invitada@example.org"
    assert identity.email_verified


def test_an_email_is_unverified_unless_the_provider_says_so() -> None:
    profile = {"sub": "109", "email": "invitada@example.org"}
    emails = [{**GITHUB_EMAILS[1], "verified": False}]

    assert not google(profile).connect(GOOGLE).identify("c", "v").email_verified
    assert not github(emails).connect(GITHUB).identify("c", "v").email_verified


@pytest.mark.parametrize(
    ("provider", "definition"),
    [
        (google({"sub": "109"}), GOOGLE),
        (google({**GOOGLE_PROFILE, "email_verified": "yes"}), GOOGLE),
        (google(GOOGLE_PROFILE, status=500), GOOGLE),
        (google([]), GOOGLE),
        (FakeProvider({"/token": {"access_token": None, "error": "invalid_grant"}}), GOOGLE),
        (github([]), GITHUB),
        (github([GITHUB_EMAILS[0]]), GITHUB),
    ],
)
def test_an_unusable_answer_is_an_error_without_details(
    provider: FakeProvider, definition: ProviderDefinition
) -> None:
    with pytest.raises(IdentityProviderError) as error:
        provider.connect(definition).identify("codigo", "verificador")

    assert "example.org" not in str(error.value)
    assert error.value.__cause__ is None
