from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI

from rigor.adapters.postgres.repositories.accounts import PostgresPasswordResetRepository
from rigor.adapters.smtp.mailer import SmtpMailer
from rigor.api.main import create_app
from rigor.config import Settings
from rigor.domain.accounts import PasswordReset, UserAccount, UserRole
from rigor.domain.validation import utc_now
from rigor.domain.values import EmailAddress
from rigor.ports.mailer import MailDeliveryError
from support.accounts import Accounts, set_time
from support.api import OTHER_PASSWORD, PASSWORD, Browser, open_browser
from support.database import APP_ROLE, TestDatabase

pytestmark = pytest.mark.integration

GUEST = "invitada@example.org"


@pytest.fixture
def administrator(app: FastAPI, admin: UserAccount) -> Iterator[Browser]:
    with open_browser(app) as browser:
        browser.log_in(admin.email.value)
        yield browser


@pytest.fixture
def guest(app: FastAPI) -> Iterator[Browser]:
    with open_browser(app, "198.51.100.9") as browser:
        yield browser


def invite(administrator: Browser, email: str = GUEST, role: str = "member") -> tuple[str, str]:
    issued = administrator.post("/admin/invitations", {"email": email, "role": role}).json()
    return issued["invitation"]["id"], token_of(issued["link"])


def token_of(link: dict[str, str]) -> str:
    return link["url"].partition("#token=")[2]


def accept(guest: Browser, token: str) -> int:
    data = {"token": token, "name": "Invitada", "password": PASSWORD}
    return guest.post("/auth/invitations/accept", data).status_code


def test_an_invitation_creates_an_account(
    administrator: Browser, guest: Browser, database: TestDatabase
) -> None:
    issued = administrator.post("/admin/invitations", {"email": "Invitada@Example.org"}).json()
    token = token_of(issued["link"])

    assert issued["link"]["url"].startswith("http://127.0.0.1:5173/invitation#token=")
    assert issued["link"]["email_sent"] is False
    preview = guest.post("/auth/invitations/lookup", {"token": token}).json()
    assert (preview["email"], preview["role"]) == (GUEST, "member")

    assert accept(guest, token) == 201

    assert guest.get("/auth/session").json()["user"]["email"] == GUEST
    assert guest.get("/admin/users").status_code == 403
    assert [i["status"] for i in administrator.get("/admin/invitations").json()] == ["used"]
    with database.connect(APP_ROLE) as connection:
        [row] = connection.execute("SELECT * FROM invitation").fetchall()
    assert token not in str(row)


def test_an_invitation_works_once(
    administrator: Browser, guest: Browser, accounts: Accounts
) -> None:
    _, token = invite(administrator)
    accept(guest, token)

    assert accept(guest, token) == 404
    assert guest.post("/auth/invitations/lookup", {"token": token}).status_code == 404
    assert len(accounts.list_all()) == 2


def test_an_expired_invitation_is_rejected(
    administrator: Browser, guest: Browser, database: TestDatabase
) -> None:
    _, token = invite(administrator)
    set_time(database, "invitation", "expires_at", utc_now())

    assert accept(guest, token) == 404
    assert guest.post("/auth/invitations/lookup", {"token": token}).status_code == 404
    assert [i["status"] for i in administrator.get("/admin/invitations").json()] == ["expired"]


def test_a_revoked_invitation_is_rejected(administrator: Browser, guest: Browser) -> None:
    invitation_id, token = invite(administrator)

    assert administrator.send("DELETE", f"/admin/invitations/{invitation_id}").status_code == 204

    assert accept(guest, token) == 404
    assert accept(guest, "token-inventado") == 404


def test_regenerating_an_invitation_replaces_its_link(
    administrator: Browser, guest: Browser
) -> None:
    invitation_id, old = invite(administrator)
    path = f"/admin/invitations/{invitation_id}/regenerate"

    new = token_of(administrator.post(path).json()["link"])

    assert accept(guest, old) == 404
    assert accept(guest, new) == 201
    assert administrator.post(path).status_code == 409


def test_each_address_has_one_open_invitation(administrator: Browser) -> None:
    first, _ = invite(administrator)
    data = {"email": GUEST}

    assert administrator.post("/admin/invitations", data).status_code == 409

    administrator.send("DELETE", f"/admin/invitations/{first}")
    assert administrator.post("/admin/invitations", data).status_code == 201
    assert administrator.post(f"/admin/invitations/{first}/regenerate").status_code == 409


def test_invitations_are_for_new_people(
    administrator: Browser, member: UserAccount, admin: UserAccount
) -> None:
    data = {"email": member.email.value}

    assert administrator.post("/admin/invitations", data).status_code == 409


def test_unknown_invitations(administrator: Browser) -> None:
    path = f"/admin/invitations/{uuid4()}"

    assert administrator.send("DELETE", path).status_code == 404
    assert administrator.post(f"{path}/regenerate").status_code == 404


def test_an_invitation_ends_with_a_weak_password_unused(
    administrator: Browser, guest: Browser
) -> None:
    _, token = invite(administrator)
    data = {"token": token, "name": "Invitada", "password": "administrador1"}

    assert guest.post("/auth/invitations/accept", data).status_code == 422
    assert accept(guest, token) == 201


def test_only_administrators_manage_accounts(browser: Browser, member: UserAccount) -> None:
    browser.log_in(member.email.value)

    for method, path, data in (
        ("GET", "/admin/users", None),
        ("GET", "/admin/invitations", None),
        ("POST", "/admin/invitations", {"email": GUEST, "role": "admin"}),
        ("PUT", f"/admin/users/{member.id}/role", {"role": "admin"}),
        ("POST", f"/admin/users/{member.id}/password-reset", None),
    ):
        assert browser.send(method, path, data).status_code == 403


def reset_link(administrator: Browser, user_id: UUID) -> str:
    response = administrator.post(f"/admin/users/{user_id}/password-reset")
    assert response.status_code == 201
    return token_of(response.json())


def reset(guest: Browser, token: str) -> int:
    data = {"token": token, "password": OTHER_PASSWORD}
    return guest.post("/auth/password-reset", data).status_code


def test_a_reset_link_changes_the_password_once(
    administrator: Browser, guest: Browser, member: UserAccount, database: TestDatabase
) -> None:
    guest.log_in(member.email.value)
    token = reset_link(administrator, member.id)
    with database.connect(APP_ROLE) as connection:
        [row] = connection.execute("SELECT * FROM password_reset").fetchall()
    assert token not in str(row)

    assert reset(guest, token) == 204

    assert guest.get("/auth/session").status_code == 401
    assert guest.log_in(member.email.value).status_code == 401
    assert guest.log_in(member.email.value, OTHER_PASSWORD).status_code == 200
    assert reset(guest, token) == 404


def test_a_reset_link_used_twice_at_once_works_once(
    app: FastAPI,
    administrator: Browser,
    member: UserAccount,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = reset_link(administrator, member.id)
    both_read = Barrier(2, timeout=10)
    find = PostgresPasswordResetRepository.find_by_token_hash

    def find_and_wait(
        self: PostgresPasswordResetRepository, token_hash: str
    ) -> PasswordReset | None:
        found = find(self, token_hash)
        both_read.wait()
        return found

    monkeypatch.setattr(PostgresPasswordResetRepository, "find_by_token_hash", find_and_wait)

    def use_link(_: int) -> int:
        with open_browser(app) as browser:
            return reset(browser, token)

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(use_link, range(2))) == [204, 404]


def test_a_reset_link_unlocks_the_account(
    administrator: Browser, guest: Browser, member: UserAccount
) -> None:
    for _ in range(5):
        guest.log_in(member.email.value, "contraseña que no es")
    assert guest.log_in(member.email.value).status_code == 429

    reset(guest, reset_link(administrator, member.id))

    assert guest.log_in(member.email.value, OTHER_PASSWORD).status_code == 200


def test_expired_and_replaced_reset_links_are_rejected(
    administrator: Browser, guest: Browser, member: UserAccount, database: TestDatabase
) -> None:
    replaced = reset_link(administrator, member.id)
    current = reset_link(administrator, member.id)
    assert reset(guest, replaced) == 404

    set_time(database, "password_reset", "expires_at", utc_now())
    assert reset(guest, current) == 404
    assert administrator.post(f"/admin/users/{uuid4()}/password-reset").status_code == 404


def test_a_reset_link_does_not_open_a_disabled_account(
    administrator: Browser, guest: Browser, member: UserAccount, database: TestDatabase
) -> None:
    token = reset_link(administrator, member.id)
    with database.connect(APP_ROLE) as connection:
        connection.execute(
            "UPDATE user_account SET disabled_at = now() WHERE id = %s", (member.id,)
        )

    assert reset(guest, token) == 404


def test_disabling_an_account_ends_its_access(
    administrator: Browser, guest: Browser, member: UserAccount
) -> None:
    guest.log_in(member.email.value)
    project = guest.post("/projects", {"name": "Tesis"}).json()
    token = reset_link(administrator, member.id)
    path = f"/admin/users/{member.id}"

    for _ in range(2):
        assert administrator.post(f"{path}/disable").json()["active"] is False

    assert guest.get("/auth/session").status_code == 401
    assert guest.log_in(member.email.value).status_code == 401
    assert reset(guest, token) == 404
    assert administrator.post(f"{path}/password-reset").status_code == 409

    for _ in range(2):
        assert administrator.post(f"{path}/enable").json()["active"] is True

    assert guest.get("/auth/session").status_code == 401
    assert guest.log_in(member.email.value).status_code == 200
    assert guest.get("/projects").json() == [project]


def test_enabling_an_account_does_not_revive_its_access(
    administrator: Browser, guest: Browser, member: UserAccount
) -> None:
    guest.log_in(member.email.value)
    token = reset_link(administrator, member.id)

    administrator.post(f"/admin/users/{member.id}/disable")
    administrator.post(f"/admin/users/{member.id}/enable")

    assert guest.get("/auth/session").status_code == 401
    assert reset(guest, token) == 404


def test_a_role_change_applies_immediately(
    administrator: Browser, guest: Browser, member: UserAccount
) -> None:
    guest.log_in(member.email.value)
    path = f"/admin/users/{member.id}/role"

    for _ in range(2):
        assert administrator.send("PUT", path, {"role": "admin"}).json()["role"] == "admin"
    assert len(guest.get("/admin/users").json()) == 2

    administrator.send("PUT", path, {"role": "member"})
    assert guest.get("/admin/users").status_code == 403


def test_there_is_always_an_active_administrator(
    administrator: Browser, admin: UserAccount, accounts: Accounts
) -> None:
    other = accounts.create("otra@example.org", UserRole.ADMIN)
    own_role = f"/admin/users/{admin.id}/role"

    administrator.post(f"/admin/users/{other.id}/disable")

    # Quien está desactivado no cuenta como administrador disponible.
    assert administrator.send("PUT", own_role, {"role": "member"}).status_code == 409
    assert administrator.post(f"/admin/users/{admin.id}/disable").status_code == 409

    administrator.post(f"/admin/users/{other.id}/enable")
    assert administrator.post(f"/admin/users/{admin.id}/disable").status_code == 409
    assert administrator.send("PUT", own_role, {"role": "member"}).status_code == 200
    assert administrator.get("/admin/users").status_code == 403


def test_two_administrators_cannot_remove_each_other_at_once(
    app: FastAPI, admin: UserAccount, accounts: Accounts
) -> None:
    other = accounts.create("otra@example.org", UserRole.ADMIN)

    def demote(pair: tuple[UserAccount, UserAccount]) -> int:
        actor, target = pair
        with open_browser(app) as browser:
            browser.log_in(actor.email.value)
            return browser.send(
                "PUT", f"/admin/users/{target.id}/role", {"role": "member"}
            ).status_code

    with ThreadPoolExecutor(2) as pool:
        results = sorted(pool.map(demote, [(admin, other), (other, admin)]))

    assert results[0] == 200
    assert results[1] in {403, 409}
    assert [user.role for user in accounts.list_all()].count(UserRole.ADMIN) == 1


def test_unknown_accounts(administrator: Browser) -> None:
    path = f"/admin/users/{uuid4()}"

    assert administrator.post(f"{path}/disable").status_code == 404
    assert administrator.send("PUT", f"{path}/role", {"role": "admin"}).status_code == 404


@pytest.fixture
def mail_settings(settings: Settings) -> Settings:
    values = {"smtp_host": "smtp.example.org", "smtp_from": "rigor@example.org"}
    return settings.model_copy(update=values)


@pytest.mark.parametrize("delivered", [True, False])
def test_with_smtp_the_link_is_also_sent(
    mail_settings: Settings,
    admin: UserAccount,
    monkeypatch: pytest.MonkeyPatch,
    delivered: bool,
) -> None:
    messages: list[tuple[str, str]] = []

    def send(_self: SmtpMailer, recipient: EmailAddress, _subject: str, body: str) -> None:
        if not delivered:
            raise MailDeliveryError
        messages.append((recipient.value, body))

    monkeypatch.setattr(SmtpMailer, "send", send)
    with open_browser(create_app(mail_settings)) as browser:
        browser.log_in(admin.email.value)
        link = browser.post("/admin/invitations", {"email": GUEST}).json()["link"]

    assert link["email_sent"] is delivered
    assert "#token=" in link["url"]
    if delivered:
        [(recipient, body)] = messages
        assert recipient == GUEST
        assert link["url"] in body


def test_the_lifetime_of_an_invitation_is_configurable(
    settings: Settings, admin: UserAccount
) -> None:
    app = create_app(settings.model_copy(update={"invitation_days": 2}))
    with open_browser(app) as browser:
        browser.log_in(admin.email.value)
        browser.post("/admin/invitations", {"email": GUEST})
    with app.state.context.container.open_unit_of_work() as work:
        [invitation] = work.invitations.list_all()

    remaining = invitation.expires_at - utc_now()
    assert timedelta(days=1, hours=23) < remaining <= timedelta(days=2)
