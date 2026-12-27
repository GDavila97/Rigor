import smtplib
import ssl
from email.message import EmailMessage
from typing import Self

import pytest
from pydantic import SecretStr

from rigor.adapters.smtp.mailer import SmtpMailer
from rigor.config import MailSecurity, MailSettings
from rigor.domain.values import EmailAddress
from rigor.ports.mailer import MailDeliveryError

RECIPIENT = EmailAddress("invitada@example.org")


class FakeServer:
    def __init__(self, *, fails_at: str | None = None) -> None:
        self.steps: list[str] = []
        self.messages: list[EmailMessage] = []
        self.fails_at = fails_at

    def __call__(self, _host: str, _port: int, **_options: object) -> Self:
        return self

    def _record(self, step: str) -> None:
        self.steps.append(step)
        if step == self.fails_at:
            raise smtplib.SMTPException(RECIPIENT.value)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_error: object) -> None:
        self.steps.append("close")

    def starttls(self, *, context: ssl.SSLContext) -> None:
        assert context.verify_mode is ssl.CERT_REQUIRED
        self._record("starttls")

    def login(self, _username: str, _password: str) -> None:
        self._record("login")

    def send_message(self, message: EmailMessage) -> None:
        self._record("send")
        self.messages.append(message)

    def close(self) -> None:
        self.steps.append("close")


def make_mailer(security: MailSecurity, username: str | None = "usuario") -> SmtpMailer:
    return SmtpMailer(
        MailSettings(
            host="smtp.example.org",
            port=587,
            security=security,
            username=username,
            password=SecretStr("clave de prueba") if username else None,
            sender="rigor@example.org",
        )
    )


def test_encrypts_the_connection_before_logging_in(monkeypatch: pytest.MonkeyPatch) -> None:
    server = FakeServer()
    monkeypatch.setattr(smtplib, "SMTP", server)

    make_mailer(MailSecurity.STARTTLS).send(RECIPIENT, "Invitación", "Hola")

    assert server.steps == ["starttls", "login", "send", "close"]
    assert server.messages[0]["To"] == RECIPIENT.value
    assert server.messages[0]["Subject"] == "Invitación"


def test_supports_tls_without_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    server = FakeServer()
    monkeypatch.setattr(smtplib, "SMTP_SSL", server)

    make_mailer(MailSecurity.TLS, username=None).send(RECIPIENT, "Invitación", "Hola")

    assert server.steps == ["send", "close"]


@pytest.mark.parametrize("step", ["starttls", "login", "send"])
def test_failures_do_not_reveal_the_recipient(monkeypatch: pytest.MonkeyPatch, step: str) -> None:
    server = FakeServer(fails_at=step)
    monkeypatch.setattr(smtplib, "SMTP", server)

    with pytest.raises(MailDeliveryError) as error:
        make_mailer(MailSecurity.STARTTLS).send(RECIPIENT, "Invitación", "Hola")

    assert RECIPIENT.value not in str(error.value)
    assert server.steps[-1] == "close"
    assert server.messages == []
