"""Une los puertos con sus adaptadores. Lo comparten la API, los workers y la consola."""

import hashlib
import hmac
from collections.abc import Mapping
from dataclasses import dataclass, field

from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from rigor.adapters.disk.file_storage import DiskFileStorage
from rigor.adapters.documents.docx import DocxExtractor
from rigor.adapters.documents.grobid import GrobidClient, PdfExtractor
from rigor.adapters.documents.latex import LatexExtractor
from rigor.adapters.oauth.providers import (
    GITHUB,
    GOOGLE,
    OAuthIdentityProvider,
    ProviderDefinition,
)
from rigor.adapters.postgres.engine import SEARCH_PATH_WITH_QUEUE, create_database_engine
from rigor.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rigor.adapters.procrastinate.job_queue import ProcrastinateJobQueue
from rigor.adapters.security.passwords import Argon2PasswordHasher, load_common_passwords
from rigor.adapters.smtp.mailer import SmtpMailer
from rigor.application.access.credentials import CredentialCheck, PasswordPolicy
from rigor.application.access.links import LinkDelivery
from rigor.application.access.passwords import PasswordReplacement
from rigor.config import OAuthCredentials, Settings
from rigor.domain.accounts import ExternalProvider
from rigor.domain.projects import DocumentFormat
from rigor.domain.values import EmailAddress
from rigor.ports.extractor import Extractors
from rigor.ports.file_storage import FileStorage
from rigor.ports.identity_provider import IdentityProvider
from rigor.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class Container:
    engine: Engine
    storage: FileStorage

    def open_unit_of_work(self) -> UnitOfWork:
        return PostgresUnitOfWork(sessionmaker(self.engine), ProcrastinateJobQueue)

    def close(self) -> None:
        self.engine.dispose()


@dataclass(frozen=True, slots=True)
class AccessServices:
    """Lo que necesitan las cuentas y las sesiones. Los workers no lo usan."""

    passwords: PasswordPolicy
    credentials: CredentialCheck
    links: LinkDelivery
    identity_providers: Mapping[ExternalProvider, IdentityProvider] = field(default_factory=dict)

    @property
    def password_replacement(self) -> PasswordReplacement:
        return PasswordReplacement(self.passwords, self.credentials)


def build_container(settings: Settings) -> Container:
    return Container(
        engine=create_database_engine(settings.database_url, SEARCH_PATH_WITH_QUEUE),
        storage=DiskFileStorage(settings.data_dir),
    )


def build_extractors(settings: Settings) -> Extractors:
    grobid = GrobidClient(str(settings.grobid_url), timeout_seconds=settings.grobid_timeout_seconds)
    return {
        DocumentFormat.PDF: PdfExtractor(grobid),
        DocumentFormat.DOCX: DocxExtractor(),
        DocumentFormat.LATEX: LatexExtractor(),
    }


def build_access_services(settings: Settings, container: Container) -> AccessServices:
    hasher = Argon2PasswordHasher()
    throttle_secret = derive_key(settings, "login-throttle")

    def throttle_key(email: EmailAddress) -> str:
        return hmac.new(throttle_secret, email.value.encode(), hashlib.sha256).hexdigest()

    return AccessServices(
        passwords=PasswordPolicy(hasher, load_common_passwords()),
        credentials=CredentialCheck(container.open_unit_of_work, hasher, throttle_key),
        links=LinkDelivery(
            settings.web_origin, SmtpMailer(settings.mail) if settings.mail else None
        ),
        identity_providers=_build_identity_providers(settings),
    )


def derive_key(settings: Settings, purpose: str) -> bytes:
    """Una clave distinta por uso, para que un valor firmado para uno no sirva en otro."""
    secret = settings.secret_key.get_secret_value().encode()
    return hmac.new(secret, purpose.encode(), hashlib.sha256).digest()


def _build_identity_providers(settings: Settings) -> dict[ExternalProvider, IdentityProvider]:
    configured: list[tuple[ProviderDefinition, OAuthCredentials | None]] = [
        (GOOGLE, settings.google),
        (GITHUB, settings.github),
    ]
    return {
        definition.provider: OAuthIdentityProvider(
            definition,
            client_id=credentials.client_id,
            client_secret=credentials.client_secret.get_secret_value(),
            redirect_uri=f"{settings.api_public_url}/auth/oauth/{definition.provider}/callback",
        )
        for definition, credentials in configured
        if credentials is not None
    }
