import runpy
import sys
from typing import Any

import pytest
import uvicorn

from rigor.api import __main__ as command


@pytest.fixture
def options(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    received: dict[str, Any] = {}
    monkeypatch.setattr(uvicorn, "run", lambda _app, **options: received.update(options))
    return received


def test_only_listens_on_this_machine_and_ignores_proxy_headers(options: dict[str, Any]) -> None:
    command.main([])

    assert options["host"] == "127.0.0.1"
    assert options["proxy_headers"] is False
    assert options["reload_dirs"] is None


def test_reloads_when_the_code_changes(options: dict[str, Any]) -> None:
    command.main(["--reload", "--port", "9000"])

    assert options["port"] == 9000
    assert options["reload_dirs"][0].endswith("rigor")


@pytest.mark.parametrize("module", ["rigor.api", "rigor.cli"])
def test_the_modules_can_be_executed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], module: str
) -> None:
    monkeypatch.setattr(sys, "argv", [module, "--help"])
    monkeypatch.delitem(sys.modules, f"{module}.__main__", raising=False)

    with pytest.raises(SystemExit) as result:
        runpy.run_module(module, run_name="__main__")

    assert result.value.code == 0
    assert "Rigor" in capsys.readouterr().out
