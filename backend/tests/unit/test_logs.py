import json
import logging
from collections.abc import Iterator

import pytest
import structlog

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
