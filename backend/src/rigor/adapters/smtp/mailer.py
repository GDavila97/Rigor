import smtplib
import ssl
from email.message import EmailMessage

from rigor.config import MailSecurity, MailSettings
from rigor.domain.values import EmailAddress
from rigor.ports.mailer import MailDeliveryError

TIMEOUT_SECONDS = 10


class SmtpMailer:
    def __init__(self, settings: MailSettings) -> None:
        self._settings = settings

    def send(self, recipient: EmailAddress, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self._settings.sender
        message["To"] = recipient.value
        message["Subject"] = subject
        message.set_content(body)
        try:
            with self._connect() as server:
                if self._settings.username and self._settings.password:
                    server.login(
                        self._settings.username, self._settings.password.get_secret_value()
                    )
                server.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            # El error original puede citar la dirección del destinatario.
            raise MailDeliveryError(type(error).__name__) from None

    def _connect(self) -> smtplib.SMTP:
        context = ssl.create_default_context()
        host, port = self._settings.host, self._settings.port
        if self._settings.security is MailSecurity.TLS:
            return smtplib.SMTP_SSL(host, port, timeout=TIMEOUT_SECONDS, context=context)
        server = smtplib.SMTP(host, port, timeout=TIMEOUT_SECONDS)
        try:
            server.starttls(context=context)
        except BaseException:
            server.close()
            raise
        return server
