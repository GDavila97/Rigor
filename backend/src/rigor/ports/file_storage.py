from contextlib import AbstractContextManager
from dataclasses import dataclass
from enum import StrEnum
from io import BufferedReader
from pathlib import Path
from typing import BinaryIO, Protocol
from uuid import UUID

from rigor.domain.values import Sha256, StoragePath


class FileExtension(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    TEX = "tex"
    ZIP = "zip"
    BIB = "bib"
    JSON = "json"


class UnsafePathError(Exception):
    """La ruta saldría de la carpeta de datos."""


@dataclass(frozen=True, slots=True)
class StoredFile:
    path: StoragePath
    sha256: Sha256


class FileStorage(Protocol):
    def save_project_file(
        self, project_id: UUID, content: BinaryIO, extension: FileExtension
    ) -> StoredFile: ...

    def save_shared_file(self, content: BinaryIO, extension: FileExtension) -> StoredFile: ...

    def open(self, path: StoragePath) -> BufferedReader: ...

    def delete_file(self, path: StoragePath) -> None:
        """Borra el archivo; no falla si ya no existe."""
        ...

    def delete_project(self, project_id: UUID) -> None:
        """Borra la carpeta del proyecto; no falla si ya no existe."""
        ...

    def job_directory(self, job_id: UUID) -> AbstractContextManager[Path]:
        """Carpeta temporal que se borra al salir del bloque, con éxito o con error."""
        ...
