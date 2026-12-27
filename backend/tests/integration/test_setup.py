import re
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI

from rigor.bootstrap import Container
from rigor.cli import __main__ as cli
from rigor.config import Settings
from rigor.domain.accounts import UserAccount, UserRole
from support.accounts import Accounts
from support.api import OTHER_PASSWORD, PASSWORD, Browser, open_browser

pytestmark = pytest.mark.integration

CODE = re.compile(r"(?:[2-9A-Z]{4}-){4}[2-9A-Z]{4}")
EMAIL = "admin@example.org"


def start(app: FastAPI, capsys: pytest.CaptureFixture[str]) -> str:
    """Arranca la API y devuelve lo que escribe en la consola."""
    with open_browser(app) as browser, browser.client:
        pass
    return capsys.readouterr().out


def announced_code(app: FastAPI, capsys: pytest.CaptureFixture[str]) -> str:
    [code] = CODE.findall(start(app, capsys))
    return str(code)


def set_up(browser: Browser, code: str, password: str = PASSWORD) -> int:
    data = {"code": code, "name": "Administración", "email": EMAIL, "password": password}
    return browser.post("/auth/setup", data).status_code


def test_the_code_creates_the_first_administrator(
    app: FastAPI,
    browser: Browser,
    accounts: Accounts,
    container: Container,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = announced_code(app, capsys)
    assert browser.get("/auth/options").json() == {"setup_required": True, "providers": []}
    with container.open_unit_of_work() as work:
        stored = work.settings.get("setup_code_hash")
    assert stored is not None
    assert code not in str(stored.value)

    assert set_up(browser, code) == 201

    [administrator] = accounts.list_all()
    assert administrator.role is UserRole.ADMIN
    assert browser.get("/auth/session").json()["user"]["email"] == EMAIL
    assert browser.get("/auth/options").json()["setup_required"] is False
    with container.open_unit_of_work() as work:
        assert work.settings.get("setup_code_hash") is None


def test_without_the_code_there_is_no_administrator(
    app: FastAPI, browser: Browser, accounts: Accounts, capsys: pytest.CaptureFixture[str]
) -> None:
    assert set_up(browser, "AAAA-AAAA-AAAA-AAAA-AAAA") == 403
    start(app, capsys)

    data = {"name": "Administración", "email": EMAIL, "password": PASSWORD}
    assert browser.post("/auth/setup", data).status_code == 422
    assert set_up(browser, "") == 403
    assert set_up(browser, "AAAA-AAAA-AAAA-AAAA-AAAA") == 403
    assert accounts.list_all() == []


def test_the_code_works_once(
    app: FastAPI, browser: Browser, accounts: Accounts, capsys: pytest.CaptureFixture[str]
) -> None:
    code = announced_code(app, capsys)

    assert set_up(browser, code) == 201
    assert set_up(browser, code) == 404
    assert set_up(browser, "AAAA-AAAA-AAAA-AAAA-AAAA") == 404
    assert len(accounts.list_all()) == 1


def test_a_weak_password_does_not_use_up_the_code(
    app: FastAPI, browser: Browser, capsys: pytest.CaptureFixture[str]
) -> None:
    code = announced_code(app, capsys)

    assert set_up(browser, code, "qwerty123456") == 422
    assert set_up(browser, code) == 201


def test_each_start_replaces_the_code(
    app: FastAPI, browser: Browser, capsys: pytest.CaptureFixture[str]
) -> None:
    first = announced_code(app, capsys)
    second = announced_code(app, capsys)

    assert set_up(browser, first) == 403
    assert set_up(browser, second) == 201


def test_two_simultaneous_requests_create_one_administrator(
    app: FastAPI, accounts: Accounts, capsys: pytest.CaptureFixture[str]
) -> None:
    code = announced_code(app, capsys)

    def attempt(_number: int) -> int:
        with open_browser(app) as browser:
            return set_up(browser, code)

    with ThreadPoolExecutor(4) as pool:
        results = sorted(pool.map(attempt, range(4)))

    assert results == [201, 404, 404, 404]
    assert len(accounts.list_all()) == 1


def test_with_an_administrator_no_code_is_announced(
    app: FastAPI, admin: UserAccount, capsys: pytest.CaptureFixture[str]
) -> None:
    assert not CODE.search(start(app, capsys))


@pytest.fixture
def console(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    type_password(monkeypatch, PASSWORD)
    return monkeypatch


def type_password(monkeypatch: pytest.MonkeyPatch, *answers: str) -> None:
    typed = iter(answers * 2 if len(answers) == 1 else answers)
    monkeypatch.setattr(cli, "getpass", lambda _prompt: next(typed))


CREATE = ["create-admin", "--name", "Administración", "--email", EMAIL]
RESET = ["reset-password", "--email", EMAIL]


def test_the_console_creates_the_administrator(
    console: pytest.MonkeyPatch, browser: Browser, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(CREATE)

    assert browser.log_in(EMAIL).status_code == 200
    output = capsys.readouterr().out
    assert "Administrador creado" in output
    assert PASSWORD not in output

    type_password(console, PASSWORD)
    with pytest.raises(SystemExit, match="Ya existe un administrador"):
        cli.main(CREATE)


def test_the_console_resets_a_password(
    console: pytest.MonkeyPatch, admin: UserAccount, browser: Browser
) -> None:
    browser.log_in(EMAIL)
    type_password(console, OTHER_PASSWORD)

    cli.main(RESET)

    assert browser.get("/auth/session").status_code == 401
    assert browser.log_in(EMAIL).status_code == 401
    assert browser.log_in(EMAIL, OTHER_PASSWORD).status_code == 200


@pytest.mark.parametrize(
    ("arguments", "answers", "message"),
    [
        (CREATE, (PASSWORD, OTHER_PASSWORD), "no coinciden"),
        (CREATE, ("qwerty123456",), "demasiado común"),
        (RESET, (PASSWORD,), "no corresponde a ninguna cuenta"),
    ],
)
def test_the_console_explains_what_is_wrong(
    console: pytest.MonkeyPatch,
    database: object,
    arguments: list[str],
    answers: tuple[str, ...],
    message: str,
) -> None:
    type_password(console, *answers)

    with pytest.raises(SystemExit, match=message):
        cli.main(arguments)
