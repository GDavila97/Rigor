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
        ("GROBID_URL", "https://grobid.example.org", "este equipo o a una red privada"),
        ("GROBID_URL", "http://8.8.8.8:8070", "este equipo o a una red privada"),
        ("GROBID_URL", "http://[2001:4860:4860::8888]:8070", "este equipo o a una red privada"),
        ("GROBID_TIMEOUT_SECONDS", "0", "debe ser 1 o mayor"),
    ],
)
def test_rejects_unsafe_values_without_echoing_them(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, reason: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ConfigurationError, match=f"{name}: .*{reason}") as error:
        load_settings()

    assert value == "/" or value not in str(error.value)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8070/",
        "http://[::1]:8070/",
        "http://192.0.2.10:8070/",
        "http://grobid:8070/",
        "http://host.docker.internal:8070/",
        "http://equipo.local:8070/",
    ],
)
def test_grobid_may_run_on_this_computer_or_a_private_network(
    monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    monkeypatch.setenv("GROBID_URL", url)

    assert str(load_settings().grobid_url) == url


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


@pytest.mark.parametrize(
    ("name", "value", "reason"),
    [
        ("WEB_ORIGIN", "http://rigor.example.org", "debe usar https"),
        ("WEB_ORIGIN", "https://rigor.example.org/app", "solo esquema, servidor y puerto"),
        ("WEB_ORIGIN", "*", "no es una URL válida"),
        ("API_PUBLIC_URL", "http://192.0.2.1:8000", "debe usar https"),
        ("API_PUBLIC_URL", "https://usuario:clave@example.org", "no admite credenciales"),
        ("TRUSTED_PROXIES", "proxy.local", "lista de direcciones o redes"),
        ("TRUSTED_PROXIES", "192.0.2.2, 0.0.0.0/0", "no puede incluir todas"),
        ("SESSION_IDLE_HOURS", "0", "debe ser 1 o mayor"),
        ("SESSION_MAX_DAYS", "muchos", "debe ser un número entero"),
        ("SMTP_SECURITY", "none", "debe ser uno de estos valores"),
    ],
)
def test_rejects_unsafe_access_settings(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, reason: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ConfigurationError, match=f"{name}: .*{reason}"):
        load_settings()


def test_access_settings_have_safe_defaults() -> None:
    settings = load_settings()

    assert settings.web_origin == "http://127.0.0.1:5173"
    assert settings.trusted_proxies == ()
    assert (settings.mail, settings.google, settings.github) == (None, None, None)


def test_reads_the_access_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WEB_ORIGIN", "https://rigor.example.org/")
    monkeypatch.setenv("API_PUBLIC_URL", "https://rigor.example.org/api/")
    monkeypatch.setenv("TRUSTED_PROXIES", "192.0.2.2, 2001:db8::/64")
    monkeypatch.setenv("GITHUB_CLIENT_ID", "cliente")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "secreto-de-prueba")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.org")
    monkeypatch.setenv("SMTP_FROM", "rigor@example.org")

    settings = load_settings()

    assert settings.web_origin == "https://rigor.example.org"
    assert settings.api_public_url == "https://rigor.example.org/api"
    assert [str(network) for network in settings.trusted_proxies] == [
        "192.0.2.2/32",
        "2001:db8::/64",
    ]
    assert settings.github is not None
    assert settings.mail is not None
    assert "secreto-de-prueba" not in repr(settings)


@pytest.mark.parametrize(
    "name", ["GOOGLE_CLIENT_ID", "GITHUB_CLIENT_SECRET", "SMTP_HOST", "SMTP_USERNAME"]
)
def test_related_settings_go_together(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, "valor")

    with pytest.raises(ConfigurationError, match=f"{name}.*deben definirse juntas"):
        load_settings()
