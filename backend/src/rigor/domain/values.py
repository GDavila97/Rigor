import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from rigor.domain.validation import require

EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
MAX_EMAIL_LENGTH = 254


class RecordOrigin(StrEnum):
    """Quién puso un dato: la extracción o la persona que la corrigió."""

    EXTRACTION = "extraction"
    USER = "user"


@dataclass(frozen=True, slots=True)
class EmailAddress:
    """Se guarda en minúsculas para que la misma dirección no cree dos cuentas."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()
        valid = len(normalized) <= MAX_EMAIL_LENGTH and EMAIL_PATTERN.fullmatch(normalized)
        require(bool(valid), "email", "no es un correo válido")
        object.__setattr__(self, "value", normalized)


@dataclass(frozen=True, slots=True)
class Sha256:
    value: str

    def __post_init__(self) -> None:
        valid = SHA256_PATTERN.fullmatch(self.value)
        require(bool(valid), "sha256", "debe tener 64 dígitos hexadecimales en minúsculas")


@dataclass(frozen=True, slots=True)
class StoragePath:
    """Ruta relativa a la carpeta de datos."""

    value: str

    def __post_init__(self) -> None:
        parts = self.value.split("/")
        safe = (
            not PurePosixPath(self.value).is_absolute()
            and "\\" not in self.value
            and "\0" not in self.value
            and all(part not in {"", ".", ".."} for part in parts)
        )
        require(safe, "file_path", "no es una ruta interna válida")


@dataclass(frozen=True, slots=True)
class TextSpan:
    """Posiciones en el texto extraído; el final no se incluye."""

    start: int
    end: int

    def __post_init__(self) -> None:
        require(self.start >= 0, "start_offset", "debe ser 0 o mayor")
        require(self.end > self.start, "end_offset", "debe ser mayor que el inicio")
