import json
import logging
from collections.abc import Iterator

import pytest
import sentry_sdk
import sentry_sdk.logger
from pydantic import SecretStr
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

from rigor.monitoring import COLLECT_NOTHING, configure_monitoring, strip_content

MARK = "DOCUMENT-TEXT-MARK"


class RecordingTransport(Transport):
    sent: list[str]

    def __init__(self) -> None:
        super().__init__()
        self.sent = []

    def capture_envelope(self, envelope: Envelope) -> None:
        self.sent.append(envelope.serialize().decode())


@pytest.fixture
def isolated_sentry() -> Iterator[None]:
    yield
    sentry_sdk.get_client().close()
    sentry_sdk.get_global_scope().set_client(None)


def test_stays_off_without_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_if_called(**_options: object) -> None:
        pytest.fail("Sentry must not be initialized without a DSN")

    monkeypatch.setattr(sentry_sdk, "init", fail_if_called)

    assert configure_monitoring(None) is False
    assert not sentry_sdk.get_client().is_active()


@pytest.mark.usefixtures("isolated_sentry")
def test_real_events_carry_no_document_text() -> None:
    assert configure_monitoring(SecretStr("https://public@sentry.invalid/1")) is True
    client = sentry_sdk.get_client()
    transport = RecordingTransport()
    client.transport = transport

    sentry_sdk.set_extra("paragraph", MARK)
    sentry_sdk.set_tag("title", MARK)
    sentry_sdk.add_breadcrumb(message=MARK)
    paragraph = MARK
    try:
        raise ValueError(paragraph)
    except ValueError as error:
        sentry_sdk.capture_exception(error)
    sentry_sdk.capture_message(MARK)
    logging.getLogger("rigor.test").error(MARK)
    sentry_sdk.logger.error(MARK)
    sentry_sdk.metrics.count("citations", 1, attributes={"title": MARK})
    client.flush()

    assert any("ValueError" in envelope for envelope in transport.sent)
    assert all(MARK not in envelope for envelope in transport.sent)


@pytest.mark.usefixtures("isolated_sentry")
def test_no_collection_category_is_left_to_its_default() -> None:
    configure_monitoring(SecretStr("https://public@sentry.invalid/1"))

    resolved = sentry_sdk.get_client().options["data_collection"]

    assert resolved.keys() == COLLECT_NOTHING.keys()


def test_removes_request_bodies_and_unknown_fields() -> None:
    event = strip_content(
        {
            "level": "error",
            "request": {"url": f"https://rigor.test/{MARK}", "data": MARK},
            "contexts": {"document": {"text": MARK}},
            "exception": {
                "values": [
                    {
                        "type": "ValueError",
                        "value": MARK,
                        "stacktrace": {
                            "frames": [{"function": "extract", "lineno": 7, "vars": {"text": MARK}}]
                        },
                    }
                ]
            },
        },
        {},
    )

    assert MARK not in json.dumps(event)
    assert event["exception"]["values"][0]["stacktrace"]["frames"] == [
        {"function": "extract", "lineno": 7}
    ]
