from collections.abc import Iterator
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI
from httpx2 import Response
from pydantic import SecretStr

from rigor.adapters.oauth.providers import OAuthIdentityProvider
from rigor.api.cookies import OAUTH_COOKIE, SESSION_COOKIE
from rigor.api.main import create_app
from rigor.config import Settings
from rigor.domain.accounts import ExternalProvider, UserAccount, UserRole
from rigor.domain.validation import utc_now
from rigor.domain.values import EmailAddress
from rigor.ports.identity_provider import IdentityProviderError, ProviderIdentity
from support.accounts import Accounts, set_time
from support.api import Browser, open_browser
from support.database import APP_ROLE, TestDatabase
from support.factories import make_invitation

pytestmark = pytest.mark.integration

GUEST = "invitada@example.org"
IDENTITY = ProviderIdentity(
    provider=ExternalProvider.GOOGLE,
    provider_user_id="109",
    email=GUEST,
    email_verified=True,
    name="Invitada",
)


class FakeAnswers:
    """Sustituye la conversación con el proveedor; lo demás es la app real."""

    def __init__(self) -> None:
        self.identity: ProviderIdentity | None = IDENTITY
        self.received: list[tuple[str, str]] = []

    def identify(self, code: str, code_verifier: str) -> ProviderIdentity:
        self.received.append((code, code_verifier))
        if self.identity is None:
            raise IdentityProviderError
        return self.identity


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> FakeAnswers:
    answers = FakeAnswers()
    monkeypatch.setattr(
        OAuthIdentityProvider,
        "identify",
        lambda _self, code, code_verifier: answers.identify(code, code_verifier),
    )
    return answers


@pytest.fixture
def google_app(settings: Settings) -> FastAPI:
    credentials = {
        "google_client_id": "cliente",
        "google_client_secret": SecretStr("secreto-de-prueba"),
    }
    return create_app(settings.model_copy(update=credentials))


@pytest.fixture
def visitor(google_app: FastAPI) -> Iterator[Browser]:
    with open_browser(google_app) as browser:
        yield browser


def begin(visitor: Browser) -> str:
    url: str = visitor.post("/auth/oauth/google").json()["authorization_url"]
    return parse_qs(urlsplit(url).query)["state"][0]


def finish(visitor: Browser, **query: str) -> Response:
    return visitor.get("/auth/oauth/google/callback", params=query, follow_redirects=False)


def log_in(visitor: Browser) -> str:
    """Devuelve la dirección de la web a la que se regresa."""
    response = finish(visitor, state=begin(visitor), code="codigo")
    location: str = response.headers["location"]
    assert response.status_code == 303
    return location.removeprefix("http://127.0.0.1:5173")


def add_invitation(accounts: Accounts, admin: UserAccount, email: str = GUEST) -> None:
    invitation = replace(
        make_invitation(admin.id),
        email=EmailAddress(email),
        expires_at=utc_now().replace(year=2100),
    )
    with accounts.container.open_unit_of_work() as work:
        work.invitations.add(invitation)
        work.commit()


def test_an_invited_person_enters_and_gets_an_account(
    visitor: Browser, provider: FakeAnswers, accounts: Accounts, admin: UserAccount
) -> None:
    add_invitation(accounts, admin)

    assert log_in(visitor) == "/"

    user = visitor.get("/auth/session").json()["user"]
    assert (user["email"], user["name"], user["role"]) == (GUEST, "Invitada", "member")
    assert visitor.client.cookies.get(OAUTH_COOKIE) is None
    assert visitor.post("/projects", {"name": "Tesis"}).status_code == 201

    assert log_in(visitor) == "/"
    assert len(accounts.list_all()) == 2


def test_the_name_is_optional(
    visitor: Browser, provider: FakeAnswers, accounts: Accounts, admin: UserAccount
) -> None:
    provider.identity = replace(IDENTITY, name=None)
    add_invitation(accounts, admin)
    log_in(visitor)

    assert visitor.get("/auth/session").json()["user"]["name"] == "invitada"


def test_without_an_invitation_nobody_enters(
    visitor: Browser,
    provider: FakeAnswers,
    accounts: Accounts,
    admin: UserAccount,
    database: TestDatabase,
) -> None:
    assert log_in(visitor) == "/login?error=not_invited"
    add_invitation(accounts, admin, "otra@example.org")
    assert log_in(visitor) == "/login?error=not_invited"
    add_invitation_for_guest_expired(accounts, admin, database)
    assert log_in(visitor) == "/login?error=not_invited"

    assert visitor.session_token is None
    assert accounts.list_all() == [admin]


def add_invitation_for_guest_expired(
    accounts: Accounts, admin: UserAccount, database: TestDatabase
) -> None:
    with database.connect(APP_ROLE) as connection:
        connection.execute("DELETE FROM invitation")
    add_invitation(accounts, admin)
    set_time(database, "invitation", "expires_at", utc_now())


@pytest.mark.parametrize("change", [{"email_verified": False}, {"email": "no-es-un-correo"}])
def test_an_unverified_email_is_rejected(
    visitor: Browser,
    provider: FakeAnswers,
    accounts: Accounts,
    admin: UserAccount,
    change: dict[str, object],
) -> None:
    provider.identity = replace(IDENTITY, **change)  # type: ignore[arg-type]
    add_invitation(accounts, admin)

    assert log_in(visitor) == "/login?error=unverified_email"
    assert accounts.list_all() == [admin]


def test_links_an_existing_account(
    visitor: Browser, provider: FakeAnswers, accounts: Accounts, database: TestDatabase
) -> None:
    user = accounts.create(GUEST)

    assert log_in(visitor) == "/"

    assert visitor.get("/auth/session").json()["user"]["id"] == str(user.id)
    with database.connect(APP_ROLE) as connection:
        columns = connection.execute("SELECT * FROM external_identity").description or []
    assert {column.name for column in columns} == {
        "id",
        "user_id",
        "provider",
        "provider_user_id",
        "email_verified",
        "linked_at",
    }


def test_another_provider_account_with_the_same_email_is_rejected(
    visitor: Browser, provider: FakeAnswers, accounts: Accounts
) -> None:
    accounts.create(GUEST)
    log_in(visitor)
    provider.identity = replace(IDENTITY, provider_user_id="999")

    assert log_in(visitor) == "/login?error=not_invited"


def test_a_disabled_account_cannot_enter(
    visitor: Browser, provider: FakeAnswers, accounts: Accounts, database: TestDatabase
) -> None:
    accounts.create(GUEST)
    set_time(database, "user_account", "disabled_at", utc_now())
    assert log_in(visitor) == "/login?error=not_invited"

    with database.connect(APP_ROLE) as connection:
        connection.execute("UPDATE user_account SET disabled_at = NULL")
    assert log_in(visitor) == "/"
    set_time(database, "user_account", "disabled_at", utc_now())
    assert log_in(visitor) == "/login?error=not_invited"


def test_only_finishes_what_the_same_browser_started(
    google_app: FastAPI, visitor: Browser, provider: FakeAnswers, accounts: Accounts
) -> None:
    accounts.create(GUEST)
    failed = "http://127.0.0.1:5173/login?error=failed"
    state = begin(visitor)

    with open_browser(google_app) as victim:
        assert finish(victim, state=state, code="codigo").headers["location"] == failed
        begin(victim)
        assert finish(victim, state=state, code="codigo").headers["location"] == failed
    assert finish(visitor, state=begin(visitor)).headers["location"] == failed
    assert finish(visitor, state="ñ", code="codigo").headers["location"] == failed
    assert provider.received == []


def test_a_provider_failure_returns_to_the_login_page(
    visitor: Browser, provider: FakeAnswers
) -> None:
    provider.identity = None

    assert log_in(visitor) == "/login?error=failed"


def test_the_temporary_cookie_survives_the_return_from_the_provider(visitor: Browser) -> None:
    response = visitor.post("/auth/oauth/google")

    [cookie] = [c for c in response.headers.get_list("set-cookie") if c.startswith(OAUTH_COOKIE)]
    assert "SameSite=lax" in cookie
    assert {"HttpOnly", "Secure"} <= {part.strip() for part in cookie.split(";")}
    assert SESSION_COOKIE not in cookie


def test_a_provider_without_credentials_is_not_offered(
    visitor: Browser, accounts: Accounts
) -> None:
    accounts.create("admin@example.org", UserRole.ADMIN)

    assert visitor.get("/auth/options").json() == {
        "setup_required": False,
        "providers": ["google"],
    }
    assert visitor.post("/auth/oauth/github").status_code == 404
    assert visitor.get("/auth/oauth/github/callback").status_code == 404
