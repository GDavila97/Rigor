from typing import Protocol

from rigor.domain.values import EmailAddress


class MailDeliveryError(Exception):
    """El servidor de correo no aceptó el mensaje."""


class Mailer(Protocol):
    def send(self, recipient: EmailAddress, subject: str, body: str) -> None: ...
