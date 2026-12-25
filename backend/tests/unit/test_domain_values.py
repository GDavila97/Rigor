import pytest

from rigor.domain.errors import InvalidValueError
from rigor.domain.values import EmailAddress, Sha256, StoragePath, TextSpan


def test_email_is_normalized() -> None:
    assert EmailAddress("  Persona@Example.ORG ") == EmailAddress("persona@example.org")


@pytest.mark.parametrize(
    "value", ["", "persona", "persona@", "@example.org", "a b@example.org", "a@b@c.org"]
)
def test_rejects_an_invalid_email_without_echoing_it(value: str) -> None:
    with pytest.raises(InvalidValueError, match="email: no es un correo válido"):
        EmailAddress(value)


def test_rejects_an_email_that_is_too_long() -> None:
    with pytest.raises(InvalidValueError):
        EmailAddress("a" * 250 + "@example.org")


@pytest.mark.parametrize("value", ["", "a" * 63, "a" * 65, "A" * 64, "g" * 64])
def test_rejects_an_invalid_sha256(value: str) -> None:
    with pytest.raises(InvalidValueError, match="sha256"):
        Sha256(value)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "/etc/passwd",
        "../secreto",
        "projects/../../secreto",
        "projects/./a",
        "projects//a",
        "projects/",
        "projects\\..\\a",
        "projects/a\0.pdf",
    ],
)
def test_rejects_a_path_outside_the_data_directory(value: str) -> None:
    with pytest.raises(InvalidValueError, match="file_path"):
        StoragePath(value)


def test_accepts_an_internal_path() -> None:
    assert StoragePath("projects/a/b.pdf").value == "projects/a/b.pdf"


@pytest.mark.parametrize(("start", "end"), [(-1, 5), (5, 5), (6, 5)])
def test_rejects_an_impossible_span(start: int, end: int) -> None:
    with pytest.raises(InvalidValueError):
        TextSpan(start, end)
