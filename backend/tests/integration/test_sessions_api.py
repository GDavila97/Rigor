from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI

from rigor.adapters.security.passwords import Argon2PasswordHasher
from rigor.api.cookies import SESSION_COOKIE
from rigor.api.dependencies import CSRF_HEADER
from rigor.api.main import create_app
from rigor.bootstrap import Container
from rigor.config import Settings
from rigor.domain.accounts import UserAccount
from rigor.domain.tokens import hash_token
from rigor.domain.validation import utc_now
from support.accounts import Accounts, set_time
from support.api import OTHER_PASSWORD, PASSWORD, Browser, open_browser
from support.database import APP_ROLE, TestDatabase

pytestmark = pytest.mark.integration


def test_the_session_travels_in_a_protected_cookie(
    browser: Browser, member: UserAccount, accounts: Accounts
) -> None:
    response = browser.log_in(member.email.value)

    [cookie] = [
        value
        for value in response.headers.get_list("set-cookie")
        if value.startswith(f"{SESSION_COOKIE}=")
    ]
    attributes = {part.strip().lower() for part in cookie.split(";")[1:]}
    assert {"httponly", "secure", "samesite=strict", "path=/"} <= attributes
    assert not any(attribute.startswith("domain") for attribute in attributes)

    token = browser.session_token
    assert token is not None
    assert token not in response.text
    [session] = accounts.sessions(member.id)
    assert session.token_hash == hash_token(token)
    assert str(session.ip) == "192.0.2.10"


def test_logging_in_replaces_the_previous_session(
    browser: Browser, member: UserAccount, accounts: Accounts
) -> None:
    browser.client.cookies.set(
        SESSION_COOKIE, "elegida-por-otra-persona", domain="testserver.local"
    )
    browser.log_in(member.email.value)
    first = browser.session_token
    browser.log_in(member.email.value)
    second = browser.session_token

    assert first != "elegida-por-otra-persona"
    assert first != second
    assert [session.token_hash for session in accounts.sessions(member.id)] == [
        hash_token(second or "")
    ]


@pytest.mark.parametrize(
    ("column", "age"),
    [("last_seen_at", timedelta(hours=24)), ("expires_at", timedelta(0))],
)
def test_a_session_expires(
    browser: Browser,
    member: UserAccount,
    accounts: Accounts,
    database: TestDatabase,
    column: str,
    age: timedelta,
) -> None:
    browser.log_in(member.email.value)
    assert browser.get("/auth/session").status_code == 200

    set_time(database, "session", column, utc_now() - age)

    assert browser.get("/auth/session").status_code == 401
    assert accounts.sessions(member.id) == []


def test_using_a_session_keeps_it_alive(
    browser: Browser, member: UserAccount, accounts: Accounts, database: TestDatabase
) -> None:
    browser.log_in(member.email.value)
    before = utc_now() - timedelta(hours=23)
    set_time(database, "session", "last_seen_at", before)

    assert browser.get("/auth/session").status_code == 200

    [session] = accounts.sessions(member.id)
    assert session.last_seen_at > before + timedelta(hours=22)


def test_expired_sessions_are_cleaned_up(
    app: FastAPI, member: UserAccount, accounts: Accounts, database: TestDatabase
) -> None:
    with open_browser(app) as old, open_browser(app) as new:
        old.log_in(member.email.value)
        set_time(database, "session", "expires_at", utc_now())
        new.log_in(member.email.value)

        assert len(accounts.sessions(member.id)) == 1


def test_logging_out_ends_the_session(
    browser: Browser, member: UserAccount, accounts: Accounts
) -> None:
    browser.log_in(member.email.value)
    token = browser.session_token or ""

    assert browser.post("/auth/logout").status_code == 204

    assert browser.session_token is None
    browser.client.cookies.set(SESSION_COOKIE, token, domain="testserver.local")
    assert browser.get("/auth/session").status_code == 401


def test_lists_and_closes_sessions(app: FastAPI, member: UserAccount) -> None:
    with open_browser(app) as here, open_browser(app) as phone, open_browser(app) as other:
        for browser in (here, phone, other):
            browser.log_in(member.email.value)
        phone_id = next(s["id"] for s in phone.get("/auth/sessions").json() if s["current"])

        assert len(here.get("/auth/sessions").json()) == 3
        assert here.send("DELETE", f"/auth/sessions/{phone_id}").status_code == 204
        assert phone.get("/auth/session").status_code == 401
        assert other.get("/auth/session").status_code == 200

        assert here.send("DELETE", "/auth/sessions").status_code == 204
        assert other.get("/auth/session").status_code == 401
        assert [s["current"] for s in here.get("/auth/sessions").json()] == [True]


def test_nobody_closes_the_sessions_of_others(
    app: FastAPI, member: UserAccount, admin: UserAccount, accounts: Accounts
) -> None:
    with open_browser(app) as theirs, open_browser(app) as mine:
        theirs.log_in(member.email.value)
        mine.log_in(admin.email.value)
        [session] = accounts.sessions(member.id)

        assert mine.send("DELETE", f"/auth/sessions/{session.id}").status_code == 404
        assert mine.send("DELETE", f"/auth/sessions/{uuid4()}").status_code == 404
        assert theirs.get("/auth/session").status_code == 200


def change_password(browser: Browser, current: str, new: str) -> int:
    data = {"current_password": current, "password": new}
    return browser.post("/auth/password", data).status_code


def test_changing_the_password_closes_the_other_sessions(app: FastAPI, member: UserAccount) -> None:
    with open_browser(app) as here, open_browser(app) as other:
        here.log_in(member.email.value)
        other.log_in(member.email.value)

        assert change_password(here, PASSWORD, OTHER_PASSWORD) == 204

        assert here.get("/auth/session").status_code == 200
        assert other.get("/auth/session").status_code == 401
        assert other.log_in(member.email.value).status_code == 401
        assert other.log_in(member.email.value, OTHER_PASSWORD).status_code == 200


def test_changing_the_password_requires_the_current_one(
    browser: Browser, member: UserAccount
) -> None:
    browser.log_in(member.email.value)

    assert change_password(browser, OTHER_PASSWORD, "otra clave larga y rara") == 401
    assert change_password(browser, PASSWORD, "administrador1") == 422
    for _ in range(4):
        change_password(browser, OTHER_PASSWORD, "otra clave larga y rara")
    assert change_password(browser, PASSWORD, "otra clave larga y rara") == 429


def test_an_account_without_password_cannot_change_it(
    browser: Browser, member: UserAccount, database: TestDatabase
) -> None:
    browser.log_in(member.email.value)
    with database.connect(APP_ROLE) as connection:
        connection.execute("UPDATE user_account SET password_hash = NULL")

    assert change_password(browser, PASSWORD, OTHER_PASSWORD) == 409


def test_old_hashes_are_updated_when_logging_in(
    browser: Browser, member: UserAccount, accounts: Accounts, container: Container
) -> None:
    older = Argon2PasswordHasher(memory_kib=8 * 1024, passes=1, threads=1)
    with container.open_unit_of_work() as work:
        work.users.update(replace(member, password_hash=older.hash(PASSWORD)))
        work.commit()

    assert browser.log_in(member.email.value).status_code == 200

    assert "$m=65536,t=3,p=4$" in (accounts.get(member.id).password_hash or "")
    assert browser.log_in(member.email.value).status_code == 200


type Interruption = Callable[[Container, UserAccount], None]


def disable(container: Container, user: UserAccount) -> None:
    with container.open_unit_of_work() as work:
        work.users.update(replace(user, disabled_at=utc_now()))
        work.commit()


def change_hash(container: Container, user: UserAccount) -> None:
    with container.open_unit_of_work() as work:
        work.users.update(replace(user, password_hash="otro"))
        work.commit()


@pytest.mark.parametrize("interruption", [disable, change_hash])
def test_a_change_during_the_check_is_not_lost(
    app: FastAPI,
    browser: Browser,
    member: UserAccount,
    container: Container,
    monkeypatch: pytest.MonkeyPatch,
    interruption: Interruption,
) -> None:
    verify = Argon2PasswordHasher.verify

    def interrupted(self: Argon2PasswordHasher, password: str, password_hash: str | None) -> bool:
        interruption(container, member)
        return verify(self, password, password_hash)

    monkeypatch.setattr(Argon2PasswordHasher, "verify", interrupted)

    assert browser.log_in(member.email.value).status_code == 401
    assert browser.session_token is None


def test_a_password_changed_meanwhile_is_not_overwritten(
    browser: Browser, member: UserAccount, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser.log_in(member.email.value)
    verify = Argon2PasswordHasher.verify

    def interrupted(self: Argon2PasswordHasher, password: str, password_hash: str | None) -> bool:
        change_hash(container, member)
        return verify(self, password, password_hash)

    monkeypatch.setattr(Argon2PasswordHasher, "verify", interrupted)

    assert change_password(browser, PASSWORD, OTHER_PASSWORD) == 409


def test_changes_without_the_csrf_token_are_rejected(
    app: FastAPI, browser: Browser, member: UserAccount
) -> None:
    credentials = {"email": member.email.value, "password": PASSWORD}
    assert browser.client.post("/auth/login", json=credentials).status_code == 403
    anonymous_token = browser.csrf()
    browser.log_in(member.email.value)

    with open_browser(app) as attacker:
        foreign_token = attacker.csrf()
    for headers in (
        {},
        {CSRF_HEADER: ""},
        {CSRF_HEADER: "inventado"},
        anonymous_token,
        foreign_token,
    ):
        response = browser.client.post("/projects", json={"name": "Tesis"}, headers=headers)
        assert response.status_code == 403

    assert browser.get("/projects").json() == []
    assert browser.post("/projects", {"name": "Tesis"}).status_code == 201


def test_the_session_response_includes_its_csrf_token(
    browser: Browser, member: UserAccount
) -> None:
    logged_in = browser.log_in(member.email.value).json()["csrf_token"]

    assert browser.get("/auth/session").json()["csrf_token"] == logged_in
    assert browser.csrf() == {CSRF_HEADER: logged_in}


WRONG = "contraseña que no es"


def test_repeated_failures_lock_the_account(
    app: FastAPI, browser: Browser, member: UserAccount, database: TestDatabase
) -> None:
    results = [browser.log_in(member.email.value, WRONG).status_code for _ in range(5)]
    locked = browser.log_in(member.email.value)

    assert results == [401] * 5
    assert locked.status_code == 429
    assert 0 < int(locked.headers["retry-after"]) <= 60
    with open_browser(app, "198.51.100.9") as elsewhere:
        assert elsewhere.log_in(member.email.value).status_code == 429

    set_time(database, "login_throttle", "locked_until", utc_now())
    assert browser.log_in(member.email.value).status_code == 200
    assert browser.log_in(member.email.value, WRONG).status_code == 401


def test_simultaneous_attempts_do_not_avoid_the_lock(
    settings: Settings, member: UserAccount
) -> None:
    app = create_app(settings.model_copy(update={"auth_requests_per_minute": 100}))

    def attempt(_number: int) -> int:
        with open_browser(app) as browser:
            return browser.log_in(member.email.value, WRONG).status_code

    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(attempt, range(12)))

    assert results.count(401) == 5
    assert results.count(429) == 7


def test_an_unknown_account_answers_like_a_wrong_password(
    settings: Settings, member: UserAccount, monkeypatch: pytest.MonkeyPatch
) -> None:
    checked = []
    verify = Argon2PasswordHasher.verify

    def spy(self: Argon2PasswordHasher, password: str, password_hash: str | None) -> bool:
        checked.append(password_hash is not None)
        return verify(self, password, password_hash)

    monkeypatch.setattr(Argon2PasswordHasher, "verify", spy)
    app = create_app(settings)

    def answers(email: str) -> list[tuple[int, str]]:
        with open_browser(app) as browser:
            responses = [browser.log_in(email, WRONG) for _ in range(6)]
        return [(response.status_code, response.text) for response in responses]

    known, unknown = answers(member.email.value), answers("nadie@example.org")

    assert known == unknown
    # Las dos cuestan lo mismo: siempre se calcula un hash.
    assert checked == [True] * 5 + [False] * 5


def test_the_lock_does_not_store_the_address(
    browser: Browser, database: TestDatabase, member: UserAccount
) -> None:
    browser.log_in("nadie@example.org", WRONG)

    with database.connect(APP_ROLE) as connection:
        [row] = connection.execute("SELECT * FROM login_throttle").fetchall()
    assert "nadie" not in str(row)


def test_limits_the_requests_of_each_address(settings: Settings, database: TestDatabase) -> None:
    app = create_app(settings.model_copy(update={"auth_requests_per_minute": 3}))

    with open_browser(app) as browser, open_browser(app, "198.51.100.9") as other:
        results = [browser.get("/auth/csrf") for _ in range(4)]

        assert [response.status_code for response in results] == [200, 200, 200, 429]
        assert int(results[-1].headers["retry-after"]) > 0
        assert browser.get("/health").status_code == 200
        assert other.get("/auth/csrf").status_code == 200


def test_the_limit_uses_the_address_given_by_the_trusted_proxy(
    settings: Settings, database: TestDatabase
) -> None:
    values = {"auth_requests_per_minute": 1, "trusted_proxies": ("192.0.2.2/32",)}
    app = create_app(Settings.model_validate(settings.model_dump() | values))

    def ask(socket: str, claimed: str) -> int:
        with open_browser(app, socket) as browser:
            return browser.get("/auth/csrf", headers={"cf-connecting-ip": claimed}).status_code

    assert [ask("192.0.2.2", f"203.0.113.{number}") for number in (1, 2, 1)] == [200, 200, 429]
    assert [ask("198.51.100.9", f"203.0.113.{number}") for number in (3, 4)] == [200, 429]
