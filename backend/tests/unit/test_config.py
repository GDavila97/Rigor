from pathlib import Path

import pytest

from rigor.config import ConfigurationError, load_migration_settings, load_settings

pytestmark = pytest.mark.usefixtures("valid_environment")


def test_loads_a_valid_environment() -> None:
    settings = load_settings()

    assert settings.log_level == "INFO"
    assert settings.sentry_dsn is None


@pytest.mark.parametrize("name", ["SECRET_KEY", "DATABASE_URL", "DATA_DIR"])
def test_names_the_missing_variable(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.delenv(name)

    with pytest.raises(ConfigurationError, match=f"{name}: es obligatoria"):
        load_settings()


def test_treats_a_blank_variable_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRET_KEY", "")

    with pytest.raises(ConfigurationError, match="SECRET_KEY: es obligatoria"):
        load_settings()


def test_reports_every_problem_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY")
    monkeypatch.delenv("DATABASE_URL")

    with pytest.raises(ConfigurationError) as error:
        load_settings()

    assert "SECRET_KEY" in str(error.value)
    assert "DATABASE_URL" in str(error.value)


@pytest.mark.parametrize(
    ("name", "value", "reason"),
    [
        ("SECRET_KEY", "short-key", "al menos 32 caracteres"),
        ("SECRET_KEY", "ab" * 32, "demasiado repetitiva"),
        ("DATABASE_URL", "postgresql://rigor@127.0.0.1/rigor", "debe incluir una contraseña"),
        ("DATABASE_URL", "postgresql://rigor:1234@127.0.0.1/rigor", "debe incluir una contraseña"),
        (
            "DATABASE_URL",
            "mysql://rigor:test-only-password@127.0.0.1/rigor",
            "debe usar uno de estos esquemas: .*postgresql",
        ),
        ("DATA_DIR", "relative/path", "debe ser una ruta absoluta"),
        ("DATA_DIR", "/", "no puede ser la raíz"),
        ("DATA_DIR", "/carpeta-inexistente", "debe ser una carpeta existente"),
        ("GROBID_URL", "not-a-url", "no es una URL válida"),
        ("LOG_LEVEL", "LOUD", "debe ser uno de estos valores: .* o 'ERROR'"),
        ("GROBID_URL", "http://" + "a" * 3000, "no es válida"),
    ],
)
def test_rejects_unsafe_values_without_echoing_them(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, reason: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ConfigurationError, match=f"{name}: .*{reason}") as error:
        load_settings()

    assert value == "/" or value not in str(error.value)


def test_hides_secrets_when_printed(valid_environment: dict[str, str]) -> None:
    assert valid_environment["SECRET_KEY"] not in repr(load_settings())


def test_rejects_a_data_directory_without_write_access(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    protected = tmp_path / "protegida"
    protected.mkdir(mode=0o500)
    monkeypatch.setenv("DATA_DIR", str(protected))

    with pytest.raises(ConfigurationError, match="DATA_DIR: debe permitir lectura y escritura"):
        load_settings()


def test_migrations_use_their_own_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MIGRATIONS_DATABASE_URL", raising=False)
    with pytest.raises(ConfigurationError, match="MIGRATIONS_DATABASE_URL: es obligatoria"):
        load_migration_settings()

    url = "postgresql://rigor_migrations:test-only-password@127.0.0.1:5432/rigor"
    monkeypatch.setenv("MIGRATIONS_DATABASE_URL", url)
    assert str(load_migration_settings().migrations_database_url) == url
