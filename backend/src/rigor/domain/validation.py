from datetime import UTC, datetime

from rigor.domain.errors import InvalidValueError

type JsonValue = bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"] | None
type JsonObject = dict[str, JsonValue]


def utc_now() -> datetime:
    return datetime.now(UTC)


def require(condition: bool, field: str, reason: str) -> None:
    if not condition:
        raise InvalidValueError(field, reason)


def require_text(field: str, value: str, max_length: int | None = None) -> None:
    require(bool(value.strip()), field, "no puede estar vacío")
    require("\0" not in value, field, "contiene un carácter no permitido")
    if max_length is not None:
        require(len(value) <= max_length, field, f"admite hasta {max_length} caracteres")


def require_positive(field: str, value: int | None) -> None:
    require(value is None or value >= 1, field, "debe ser 1 o mayor")


def require_fraction(field: str, value: float | None) -> None:
    require(value is None or 0 <= value <= 1, field, "debe estar entre 0 y 1")


def require_timezone(field: str, value: datetime | None) -> None:
    require(value is None or value.tzinfo is not None, field, "debe incluir la zona horaria")
