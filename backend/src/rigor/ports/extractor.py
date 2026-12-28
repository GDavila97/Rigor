from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import BinaryIO, Protocol

from rigor.domain.extraction.model import RawDocument
from rigor.domain.projects import DocumentFormat
from rigor.ports.file_storage import FileExtension


class ExtractionFailure(StrEnum):
    UNREADABLE = "unreadable"
    TOO_COMPLEX = "too_complex"
    NO_TEXT = "no_text"
    SERVICE_BUSY = "service_busy"
    SERVICE_TIMEOUT = "service_timeout"
    SERVICE_UNAVAILABLE = "service_unavailable"


RETRYABLE = frozenset(
    {
        ExtractionFailure.SERVICE_BUSY,
        ExtractionFailure.SERVICE_TIMEOUT,
        ExtractionFailure.SERVICE_UNAVAILABLE,
    }
)


class ExtractionError(Exception):
    """Solo lleva el motivo: un mensaje podría citar el documento."""

    def __init__(self, failure: ExtractionFailure) -> None:
        super().__init__(failure.value)
        self.failure = failure

    @property
    def is_permanent(self) -> bool:
        return self.failure not in RETRYABLE


@dataclass(frozen=True, slots=True)
class SourceDocument:
    content: BinaryIO
    extension: FileExtension
    # Archivos .bib subidos junto con el documento.
    bibliographies: Sequence[bytes] = ()


class Extractor(Protocol):
    def read(self, document: SourceDocument) -> RawDocument:
        """Lee el documento. Lanza `ExtractionError` si no puede."""
        ...


type Extractors = Mapping[DocumentFormat, Extractor]
