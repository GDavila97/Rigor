import os
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from ipaddress import IPv4Network, IPv6Network, ip_address, ip_network
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BeforeValidator,
    Field,
    HttpUrl,
    PostgresDsn,
    SecretStr,
    ValidationError,
    model_validator,
)
from pydantic_core import ErrorDetails
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MIN_SECRET_LENGTH = 32
MIN_SECRET_DISTINCT_CHARACTERS = 10
MIN_DATABASE_PASSWORD_LENGTH = 12
REQUIRED_TOGETHER = (
    ("google_client_id", "google_client_secret"),
    ("github_client_id", "github_client_secret"),
    ("smtp_host", "smtp_from"),
    ("smtp_username", "smtp_password"),
)
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]"})
PRIVATE_SUFFIXES = (".internal", ".local", ".localhost")

type IPNetwork = IPv4Network | IPv6Network


class ConfigurationError(Exception):
    """Falta configuración de arranque o es insegura."""


def _require_strong_secret(value: SecretStr) -> SecretStr:
    secret = value.get_secret_value()
    if len(secret) < MIN_SECRET_LENGTH:
        raise ValueError(f"debe tener al menos {MIN_SECRET_LENGTH} caracteres")
    if len(set(secret)) < MIN_SECRET_DISTINCT_CHARACTERS:
        raise ValueError("es demasiado repetitiva; genera un valor aleatorio")
    return value


def _require_database_password(value: PostgresDsn) -> PostgresDsn:
    for host in value.hosts():
        if len(host["password"] or "") < MIN_DATABASE_PASSWORD_LENGTH:
            raise ValueError(
                f"debe incluir una contraseña de al menos {MIN_DATABASE_PASSWORD_LENGTH} caracteres"
            )
    return value


def _require_writable_directory(value: Path) -> Path:
    if not value.is_absolute():
        raise ValueError("debe ser una ruta absoluta")
    if value == Path(value.anchor):
        raise ValueError("no puede ser la raíz del sistema de archivos")
    if not value.is_dir():
        raise ValueError("debe ser una carpeta existente")
    if not os.access(value, os.R_OK | os.W_OK | os.X_OK):
        raise ValueError("debe permitir lectura y escritura")
    return value


def _parse_public_url(value: object) -> str:
    try:
        url = HttpUrl(str(value))
    except ValidationError:
        raise ValueError("no es una URL válida") from None
    return _require_public_url(url)


def _require_public_url(value: HttpUrl) -> str:
    if value.scheme != "https" and value.host not in LOCAL_HOSTS:
        raise ValueError("debe usar https, salvo en este equipo")
    if value.username or value.password or value.query or value.fragment:
        raise ValueError("no admite credenciales, parámetros ni fragmentos")
    return str(value).rstrip("/")


def _require_origin(value: str) -> str:
    if value.count("/") > 2:
        raise ValueError("debe incluir solo esquema, servidor y puerto")
    return value


def _require_private_host(value: HttpUrl) -> HttpUrl:
    """GROBID recibe el PDF completo: solo se admite un servidor propio."""
    host = (value.host or "").strip("[]")
    try:
        is_private = not ip_address(host).is_global
    except ValueError:
        # Un nombre sin puntos es de la red de Docker o del archivo hosts.
        is_private = "." not in host or host.endswith(PRIVATE_SUFFIXES)
    if not is_private:
        raise ValueError("debe apuntar a este equipo o a una red privada")
    return value


def _split_networks(value: object) -> object:
    if not isinstance(value, str):
        return value
    try:
        networks = tuple(ip_network(part.strip()) for part in value.split(","))
    except ValueError:
        raise ValueError("debe ser una lista de direcciones o redes separadas por comas") from None
    if any(network.prefixlen == 0 for network in networks):
        raise ValueError("no puede incluir todas las direcciones")
    return networks


type DatabaseUrl = Annotated[PostgresDsn, AfterValidator(_require_database_password)]


class EnvironmentSettings(BaseSettings):
    # Un valor vacío cuenta como ausente: un .env.example sin editar no arranca la app.
    model_config = SettingsConfigDict(
        env_ignore_empty=True, extra="ignore", frozen=True, hide_input_in_errors=True
    )


class MailSecurity(StrEnum):
    STARTTLS = "starttls"
    TLS = "tls"


@dataclass(frozen=True, slots=True)
class MailSettings:
    host: str
    port: int
    security: MailSecurity
    username: str | None
    password: SecretStr | None
    sender: str


@dataclass(frozen=True, slots=True)
class OAuthCredentials:
    client_id: str
    client_secret: SecretStr


class MigrationSettings(EnvironmentSettings):
    migrations_database_url: DatabaseUrl


class Settings(EnvironmentSettings):
    secret_key: Annotated[SecretStr, AfterValidator(_require_strong_secret)]
    database_url: DatabaseUrl
    data_dir: Annotated[Path, AfterValidator(_require_writable_directory)]
    grobid_url: Annotated[HttpUrl, AfterValidator(_require_private_host)] = HttpUrl(
        "http://127.0.0.1:8070"
    )
    grobid_timeout_seconds: int = Field(default=300, ge=1)
    ollama_base_url: HttpUrl = HttpUrl("http://127.0.0.1:11434")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    sentry_dsn: SecretStr | None = None

    web_origin: Annotated[
        str, BeforeValidator(_parse_public_url), AfterValidator(_require_origin)
    ] = "http://127.0.0.1:5173"
    api_public_url: Annotated[str, BeforeValidator(_parse_public_url)] = "http://127.0.0.1:8000"
    trusted_proxies: Annotated[
        tuple[IPNetwork, ...], NoDecode, BeforeValidator(_split_networks)
    ] = ()
    auth_requests_per_minute: int = Field(default=30, ge=1)

    session_idle_hours: int = Field(default=24, ge=1)
    session_max_days: int = Field(default=14, ge=1)
    invitation_days: int = Field(default=7, ge=1)
    password_reset_hours: int = Field(default=24, ge=1)

    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: MailSecurity = MailSecurity.STARTTLS
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None

    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    github_client_id: str | None = None
    github_client_secret: SecretStr | None = None

    @model_validator(mode="after")
    def _require_complete_groups(self) -> Self:
        for first, second in REQUIRED_TOGETHER:
            if (getattr(self, first) is None) != (getattr(self, second) is None):
                raise ValueError(f"{first.upper()} y {second.upper()} deben definirse juntas")
        return self

    @property
    def session_idle_limit(self) -> timedelta:
        return timedelta(hours=self.session_idle_hours)

    @property
    def session_lifetime(self) -> timedelta:
        return timedelta(days=self.session_max_days)

    @property
    def invitation_lifetime(self) -> timedelta:
        return timedelta(days=self.invitation_days)

    @property
    def password_reset_lifetime(self) -> timedelta:
        return timedelta(hours=self.password_reset_hours)

    @property
    def mail(self) -> MailSettings | None:
        if self.smtp_host is None or self.smtp_from is None:
            return None
        return MailSettings(
            host=self.smtp_host,
            port=self.smtp_port,
            security=self.smtp_security,
            username=self.smtp_username,
            password=self.smtp_password,
            sender=self.smtp_from,
        )

    @property
    def google(self) -> OAuthCredentials | None:
        return _credentials(self.google_client_id, self.google_client_secret)

    @property
    def github(self) -> OAuthCredentials | None:
        return _credentials(self.github_client_id, self.github_client_secret)


def _credentials(client_id: str | None, secret: SecretStr | None) -> OAuthCredentials | None:
    if client_id is None or secret is None:
        return None
    return OAuthCredentials(client_id, secret)


def load_settings() -> Settings:
    return _load(Settings)


def load_migration_settings() -> MigrationSettings:
    return _load(MigrationSettings)


def _load[T: EnvironmentSettings](settings: type[T]) -> T:
    try:
        return settings()
    except ValidationError as error:
        # El error original se descarta porque podría contener secretos.
        raise ConfigurationError(_describe(error)) from None


def _describe(error: ValidationError) -> str:
    lines = ["Configuración inválida. Revisa estas variables de entorno:"]
    for issue in error.errors(include_input=False, include_url=False):
        if issue["loc"]:
            lines.append(f"  - {str(issue['loc'][0]).upper()}: {_explain(issue)}")
        else:
            lines.append(f"  - {_explain(issue)}")
    return "\n".join(lines)


def _explain(issue: ErrorDetails) -> str:
    context = issue.get("ctx", {})
    match issue["type"]:
        case "missing":
            return "es obligatoria"
        case "value_error":
            return str(context["error"])
        case "greater_than_equal":
            return f"debe ser {context['ge']} o mayor"
        case "int_parsing":
            return "debe ser un número entero"
        case "literal_error" | "enum":
            return f"debe ser uno de estos valores: {context['expected'].replace(' or ', ' o ')}"
        case "url_scheme":
            return f"debe usar uno de estos esquemas: {context['expected_schemes']}"
        case "url_parsing":
            return "no es una URL válida"
        case _:
            return "no es válida"
