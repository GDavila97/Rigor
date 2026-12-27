import json
import logging
from collections.abc import Iterator

import pytest
import structlog

from rigor.application.access.events import SecurityEvent, record_event
from rigor.logs import configure_logging


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = root.handlers, root.level
    yield
    root.handlers, root.level = handlers, level
    structlog.reset_defaults()


def test_structlog_events_are_json(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    structlog.get_logger("rigor.test").info("Etapa terminada", project_id="p1")

    record = json.loads(capsys.readouterr().out)
    assert record["event"] == "Etapa terminada"
    assert record["project_id"] == "p1"
    assert record["level"] == "info"


def test_uvicorn_records_are_json(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    logging.getLogger("uvicorn.error").warning("shutting down")

    assert json.loads(capsys.readouterr().out)["event"] == "shutting down"


def test_level_is_respected(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("WARNING")

    structlog.get_logger("rigor.test").info("ignored")

    assert capsys.readouterr().out == ""


def test_exceptions_are_logged_without_their_message(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    paragraph = "texto del documento"

    try:
        try:
            raise ValueError(paragraph)
        except ValueError as error:
            raise RuntimeError(paragraph) from error
    except RuntimeError as error:
        structlog.get_logger("rigor.test").exception("Etapa fallida")
        logging.getLogger("uvicorn.error").error("failed", exc_info=error)

    output = capsys.readouterr().out
    assert paragraph not in output
    for line in output.splitlines():
        causes = json.loads(line)["exception"]
        assert [cause["type"] for cause in causes] == ["RuntimeError", "ValueError"]
        assert "test_logs.py" in causes[0]["frames"][0]


def test_an_exception_log_without_an_active_error_is_still_valid(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")

    structlog.get_logger("rigor.test").error("Sin error activo", exc_info=True)

    assert "exception" not in json.loads(capsys.readouterr().out)


def test_access_records_omit_the_parameters(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d', "127.0.0.1:5", "GET", "/callback?code=secreto", "1.1", 303
    )
    logging.getLogger("uvicorn.access").info("%(status)s", {"status": 303})

    output = capsys.readouterr().out
    assert "secreto" not in output
    assert "GET /callback HTTP/1.1" in output


def test_security_events_ignore_the_level(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("ERROR")

    record_event(SecurityEvent.LOGIN_FAILED, None)

    record = json.loads(capsys.readouterr().out)
    assert (record["type"], record["user_id"]) == ("login_failed", None)
    assert "timestamp" in record
