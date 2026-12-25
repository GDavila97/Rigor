import pytest

from rigor.config import ConfigurationError, load_settings

pytestmark = pytest.mark.usefixtures("valid_environment")


def test_loads_a_valid_environment() -> None:
    settings = load_settings()

    assert settings.log_level == "INFO"
    assert settings.sentry_dsn is None


@pytest.mark.parametrize("name", ["SECRET_KEY", "DATABASE_URL"])
def test_names_the_missing_variable(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.delenv(name)

    with pytest.raises(ConfigurationError, match=f"{name}: is required"):
        load_settings()


def test_treats_a_blank_variable_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRET_KEY", "")

    with pytest.raises(ConfigurationError, match="SECRET_KEY: is required"):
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
        ("SECRET_KEY", "short-key", "at least 32 characters"),
        ("SECRET_KEY", "ab" * 32, "too repetitive"),
        ("DATABASE_URL", "postgresql://rigor@127.0.0.1/rigor", "must include a password"),
        ("DATABASE_URL", "postgresql://rigor:1234@127.0.0.1/rigor", "must include a password"),
        ("DATABASE_URL", "mysql://rigor:test-only-password@127.0.0.1/rigor", "scheme"),
        ("GROBID_URL", "not-a-url", "valid URL"),
        ("LOG_LEVEL", "LOUD", "Input should be"),
    ],
)
def test_rejects_unsafe_values_without_echoing_them(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, reason: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ConfigurationError, match=f"{name}: .*{reason}") as error:
        load_settings()

    assert value not in str(error.value)


def test_hides_secrets_when_printed(valid_environment: dict[str, str]) -> None:
    assert valid_environment["SECRET_KEY"] not in repr(load_settings())
