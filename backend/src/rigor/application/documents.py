from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import PurePath
from typing import BinaryIO
from uuid import UUID

from rigor.application.analysis_jobs import DOCUMENT_NOT_FOUND, enqueue_job
from rigor.application.extraction import EXTRACTION_TASK
from rigor.application.projects import PROJECT_NOT_FOUND
from rigor.application.uploads import validate_upload
from rigor.domain.errors import InvalidValueError, NotFoundError
from rigor.domain.jobs import JobType
from rigor.domain.projects import (
    AnalysisLevel,
    DocumentFormat,
    DocumentVersion,
    ProjectStatus,
    ReferenceFile,
    ReferenceFileSource,
)
from rigor.domain.validation import require
from rigor.ports.file_storage import FileExtension, FileStorage, StoredFile
from rigor.ports.job_queue import QueueName
from rigor.ports.unit_of_work import UnitOfWorkFactory

FORMATS = {
    FileExtension.PDF: DocumentFormat.PDF,
    FileExtension.DOCX: DocumentFormat.DOCX,
    FileExtension.TEX: DocumentFormat.LATEX,
    FileExtension.ZIP: DocumentFormat.LATEX,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class UploadedFile:
    name: str
    content: BinaryIO

    @property
    def extension(self) -> str:
        return PurePath(self.name).suffix.lower().removeprefix(".")


@dataclass(frozen=True, slots=True)
class UploadDocument:
    """Guarda el documento como una versión nueva y encola su extracción."""

    open_unit_of_work: UnitOfWorkFactory
    storage: FileStorage

    def __call__(
        self,
        *,
        project_id: UUID,
        owner_id: UUID,
        document: UploadedFile,
        bibliography: UploadedFile | None = None,
        analysis_level: AnalysisLevel = AnalysisLevel.STANDARD,
    ) -> DocumentVersion:
        # Se revisa antes de bloquear el proyecto: descomprimir un archivo puede tardar.
        with self.open_unit_of_work() as work:
            if work.projects.find_owned(project_id, owner_id) is None:
                raise NotFoundError(PROJECT_NOT_FOUND)
        extension = _validate(document, bibliography)
        with self.open_unit_of_work() as work, self._discard_on_error() as saved:
            project = work.projects.lock_owned(project_id, owner_id)
            if project is None or project.status is ProjectStatus.DELETING:
                raise NotFoundError(PROJECT_NOT_FOUND)
            stored = self.storage.save_project_file(project_id, document.content, extension)
            saved.append(stored)
            version = DocumentVersion(
                project_id=project_id,
                number=work.document_versions.next_number(project_id),
                file_name=document.name,
                format=FORMATS[extension],
                sha256=stored.sha256,
                file_path=stored.path,
                analysis_level=analysis_level,
            )
            work.document_versions.add(version)
            if bibliography:
                stored = self.storage.save_project_file(
                    project_id, bibliography.content, FileExtension.BIB
                )
                saved.append(stored)
                work.document_versions.add_reference_file(
                    ReferenceFile(
                        document_version_id=version.id,
                        source=ReferenceFileSource.BIBTEX,
                        file_path=stored.path,
                        sha256=stored.sha256,
                    )
                )
            enqueue_job(work, version.id, JobType.EXTRACTION, EXTRACTION_TASK, QueueName.CPU)
            work.commit()
        return version

    @contextmanager
    def _discard_on_error(self) -> Iterator[list[StoredFile]]:
        saved: list[StoredFile] = []
        try:
            yield saved
        except Exception:
            for file in saved:
                self.storage.delete_file(file.path)
            raise


@dataclass(frozen=True, slots=True)
class ListDocuments:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, project_id: UUID, *, owner_id: UUID) -> list[DocumentVersion]:
        with self.open_unit_of_work() as work:
            if work.projects.find_owned(project_id, owner_id) is None:
                raise NotFoundError(PROJECT_NOT_FOUND)
            return work.document_versions.list_by_project(project_id)


@dataclass(frozen=True, slots=True)
class GetDocument:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, version_id: UUID, *, owner_id: UUID) -> DocumentVersion:
        with self.open_unit_of_work() as work:
            version = work.document_versions.find_owned(version_id, owner_id)
        if version is None:
            raise NotFoundError(DOCUMENT_NOT_FOUND)
        return version


def _validate(document: UploadedFile, bibliography: UploadedFile | None) -> FileExtension:
    extension = next((item for item in FORMATS if item == document.extension), None)
    if extension is None:
        raise InvalidValueError("file", "debe ser un archivo .pdf, .docx, .tex o .zip")
    validate_upload(document.content, extension)
    if bibliography:
        require(extension is FileExtension.TEX, "references", "solo acompaña a un archivo .tex")
        require(
            bibliography.extension == FileExtension.BIB, "references", "debe ser un archivo .bib"
        )
        try:
            validate_upload(bibliography.content, FileExtension.BIB)
        except InvalidValueError as error:
            raise InvalidValueError("references", error.reason) from None
    return extension
