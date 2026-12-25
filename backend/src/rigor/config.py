from typing import Annotated, Literal

from pydantic import AfterValidator, HttpUrl, PostgresDsn, SecretStr, ValidationError
from pydantic_core import ErrorDetails
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SECRET_LENGTH = 32
MIN_SECRET_DISTINCT_CHARACTERS = 10
MIN_DATABASE_PASSWORD_LENGTH = 12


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


class Settings(BaseSettings):
    # Un valor vacío cuenta como ausente: un .env.example sin editar no arranca la app.
    model_config = SettingsConfigDict(
        env_ignore_empty=True, extra="ignore", frozen=True, hide_input_in_errors=True
    )

    secret_key: Annotated[SecretStr, AfterValidator(_require_strong_secret)]
    database_url: Annotated[PostgresDsn, AfterValidator(_require_database_password)]
    grobid_url: HttpUrl = HttpUrl("http://127.0.0.1:8070")
    ollama_base_url: HttpUrl = HttpUrl("http://127.0.0.1:11434")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    sentry_dsn: SecretStr | None = None


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        # El error original se descarta porque podría contener secretos.
        raise ConfigurationError(_describe(error)) from None


def _describe(error: ValidationError) -> str:
    lines = ["Configuración inválida. Revisa estas variables de entorno:"]
    for issue in error.errors(include_input=False, include_url=False):
        name = str(issue["loc"][0]).upper()
        lines.append(f"  - {name}: {_explain(issue)}")
    return "\n".join(lines)


def _explain(issue: ErrorDetails) -> str:
    context = issue.get("ctx", {})
    match issue["type"]:
        case "missing":
            return "es obligatoria"
        case "value_error":
            return str(context["error"])
        case "literal_error":
            return f"debe ser uno de estos valores: {context['expected'].replace(' or ', ' o ')}"
        case "url_scheme":
            return f"debe usar uno de estos esquemas: {context['expected_schemes']}"
        case "url_parsing":
            return "no es una URL válida"
        case _:
            return "no es válida"
