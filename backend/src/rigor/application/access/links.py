from dataclasses import dataclass
from datetime import datetime

import structlog

from rigor.domain.values import EmailAddress
from rigor.ports.mailer import MailDeliveryError, Mailer

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class IssuedLink:
    url: str
    expires_at: datetime
    email_sent: bool


@dataclass(frozen=True, slots=True)
class LinkDelivery:
    """Arma los enlaces de un solo uso y, si hay correo configurado, los envía."""

    web_origin: str
    mailer: Mailer | None

    def invitation(self, email: EmailAddress, token: str, expires_at: datetime) -> IssuedLink:
        url = self._url("invitation", token)
        body = f"Se ha creado una invitación para usar Rigor. Para aceptarla:\n\n{url}\n"
        return self._deliver(email, "Invitación a Rigor", body, url, expires_at)

    def password_reset(self, email: EmailAddress, token: str, expires_at: datetime) -> IssuedLink:
        url = self._url("password-reset", token)
        body = f"Para elegir una contraseña nueva en Rigor:\n\n{url}\n"
        return self._deliver(email, "Restablecer la contraseña de Rigor", body, url, expires_at)

    def _url(self, page: str, token: str) -> str:
        # Tras `#`, el navegador no envía el token al servidor ni en la cabecera Referer.
        return f"{self.web_origin}/{page}#token={token}"

    def _deliver(
        self, email: EmailAddress, subject: str, body: str, url: str, expires_at: datetime
    ) -> IssuedLink:
        sent = False
        if self.mailer is not None:
            try:
                self.mailer.send(email, subject, f"{body}\nEl enlace sirve una sola vez.\n")
                sent = True
            except MailDeliveryError:
                logger.warning("No se pudo enviar el correo")
        return IssuedLink(url=url, expires_at=expires_at, email_sent=sent)
