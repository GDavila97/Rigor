import hashlib
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from io import BufferedReader
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4

from rigor.domain.values import Sha256, StoragePath
from rigor.ports.file_storage import FileExtension, StoredFile, UnsafePathError

PROJECTS = "projects"
SHARED = "shared"
TEMPORARY = "tmp"
CHUNK_SIZE = 1024 * 1024
OWNER_ONLY = 0o700


class DiskFileStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve(strict=True)

    def save_project_file(
        self, project_id: UUID, content: BinaryIO, extension: FileExtension
    ) -> StoredFile:
        return self._save(self._directory(PROJECTS, project_id), content, extension)

    def save_shared_file(self, content: BinaryIO, extension: FileExtension) -> StoredFile:
        return self._save(self._root / SHARED, content, extension)

    def open(self, path: StoragePath) -> BufferedReader:
        return self._resolve(path).open("rb")

    def delete_file(self, path: StoragePath) -> None:
        self._resolve(path).unlink(missing_ok=True)

    def delete_project(self, project_id: UUID) -> None:
        _remove_directory(self._directory(PROJECTS, project_id))

    @contextmanager
    def job_directory(self, job_id: UUID) -> Iterator[Path]:
        directory = self._directory(TEMPORARY, job_id)
        # Un worker detenido de golpe pudo dejar restos de un intento anterior.
        _remove_directory(directory)
        directory.mkdir(mode=OWNER_ONLY, parents=True)
        try:
            yield directory
        finally:
            _remove_directory(directory)

    def _save(self, directory: Path, content: BinaryIO, extension: FileExtension) -> StoredFile:
        directory.mkdir(mode=OWNER_ONLY, parents=True, exist_ok=True)
        target = directory / f"{uuid4()}.{extension.value}"
        digest = hashlib.sha256()
        try:
            with target.open("xb") as file:
                while chunk := content.read(CHUNK_SIZE):
                    digest.update(chunk)
                    file.write(chunk)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return StoredFile(
            path=StoragePath(target.relative_to(self._root).as_posix()),
            sha256=Sha256(digest.hexdigest()),
        )

    def _directory(self, kind: str, owner_id: UUID) -> Path:
        base = self._root / kind
        directory = (base / str(owner_id)).resolve()
        if directory.parent != base:
            raise UnsafePathError
        return directory

    def _resolve(self, path: StoragePath) -> Path:
        # Resolver los enlaces simbólicos impide que uno apunte fuera de la carpeta de datos.
        resolved = (self._root / path.value).resolve()
        if not resolved.is_relative_to(self._root):
            raise UnsafePathError
        return resolved


def _remove_directory(directory: Path) -> None:
    if directory.exists():
        shutil.rmtree(directory)
