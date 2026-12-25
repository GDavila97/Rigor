from typing import Annotated, Literal

from pydantic import AfterValidator, HttpUrl, PostgresDsn, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SECRET_LENGTH = 32
MIN_SECRET_DISTINCT_CHARACTERS = 10
MIN_DATABASE_PASSWORD_LENGTH = 12


class ConfigurationError(Exception):
    """Startup configuration is missing or unsafe."""


def _require_strong_secret(value: SecretStr) -> SecretStr:
    secret = value.get_secret_value()
    if len(secret) < MIN_SECRET_LENGTH:
        raise ValueError(f"must have at least {MIN_SECRET_LENGTH} characters")
    if len(set(secret)) < MIN_SECRET_DISTINCT_CHARACTERS:
        raise ValueError("is too repetitive; generate a random value")
    return value


def _require_database_password(value: PostgresDsn) -> PostgresDsn:
    for host in value.hosts():
        if len(host["password"] or "") < MIN_DATABASE_PASSWORD_LENGTH:
            raise ValueError(
                f"must include a password of at least {MIN_DATABASE_PASSWORD_LENGTH} characters"
            )
    return value


class Settings(BaseSettings):
    # Blank values count as missing, so an unedited .env.example cannot start the app.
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
        # The original error is dropped because it could carry secret values.
        raise ConfigurationError(_describe(error)) from None


def _describe(error: ValidationError) -> str:
    lines = ["Invalid configuration. Check these environment variables:"]
    for issue in error.errors(include_input=False, include_url=False):
        name = str(issue["loc"][0]).upper()
        reason = "is required" if issue["type"] == "missing" else issue["msg"]
        lines.append(f"  - {name}: {reason.removeprefix('Value error, ')}")
    return "\n".join(lines)
