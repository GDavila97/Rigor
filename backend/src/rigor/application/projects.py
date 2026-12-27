from dataclasses import dataclass, replace
from typing import BinaryIO
from uuid import UUID

from rigor.domain.errors import ConflictError, NotFoundError
from rigor.domain.jobs import JobStatus
from rigor.domain.projects import (
    AnalysisLevel,
    DocumentFormat,
    DocumentVersion,
    Project,
    ProjectStatus,
)
from rigor.domain.validation import utc_now
from rigor.ports.file_storage import FileExtension, FileStorage
from rigor.ports.unit_of_work import UnitOfWorkFactory

# El mismo mensaje si no existe o si es de otra persona: no revela cuál de las dos.
PROJECT_NOT_FOUND = "No existe el proyecto"
FORMAT_EXTENSIONS = {
    DocumentFormat.PDF: FileExtension.PDF,
    DocumentFormat.DOCX: FileExtension.DOCX,
    DocumentFormat.LATEX: FileExtension.TEX,
}


@dataclass(frozen=True, slots=True)
class CreateProject:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, *, name: str, description: str | None, owner_id: UUID) -> Project:
        project = Project(name=name, description=description, owner_id=owner_id)
        with self.open_unit_of_work() as work:
            work.projects.add(project)
            work.commit()
        return project


@dataclass(frozen=True, slots=True)
class ListProjects:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, *, owner_id: UUID) -> list[Project]:
        with self.open_unit_of_work() as work:
            return work.projects.list_by_owner(owner_id)


@dataclass(frozen=True, slots=True)
class GetProject:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, project_id: UUID, *, owner_id: UUID) -> Project:
        with self.open_unit_of_work() as work:
            project = work.projects.find_owned(project_id, owner_id)
        if project is None:
            raise NotFoundError(PROJECT_NOT_FOUND)
        return project


@dataclass(frozen=True, slots=True)
class UpdateProject:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(
        self, project_id: UUID, *, owner_id: UUID, name: str, description: str | None
    ) -> Project:
        with self.open_unit_of_work() as work:
            project = work.projects.lock_owned(project_id, owner_id)
            if project is None or project.status is ProjectStatus.DELETING:
                raise NotFoundError(PROJECT_NOT_FOUND)
            updated = replace(project, name=name, description=description, updated_at=utc_now())
            work.projects.update(updated)
            work.commit()
        return updated


@dataclass(frozen=True, slots=True)
class CreateDocumentVersion:
    open_unit_of_work: UnitOfWorkFactory
    storage: FileStorage

    def __call__(
        self,
        *,
        project_id: UUID,
        owner_id: UUID,
        file_name: str,
        document_format: DocumentFormat,
        analysis_level: AnalysisLevel,
        content: BinaryIO,
    ) -> DocumentVersion:
        with self.open_unit_of_work() as work:
            project = work.projects.lock_owned(project_id, owner_id)
            if project is None or project.status is ProjectStatus.DELETING:
                raise NotFoundError(PROJECT_NOT_FOUND)
            stored = self.storage.save_project_file(
                project_id, content, FORMAT_EXTENSIONS[document_format]
            )
            try:
                version = DocumentVersion(
                    project_id=project_id,
                    number=work.document_versions.next_number(project_id),
                    file_name=file_name,
                    format=document_format,
                    sha256=stored.sha256,
                    file_path=stored.path,
                    analysis_level=analysis_level,
                )
                work.document_versions.add(version)
                work.commit()
            except Exception:
                self.storage.delete_file(stored.path)
                raise
        return version


@dataclass(frozen=True, slots=True)
class DeleteProject:
    """Borra las filas y los archivos. No espera a los trabajos en curso: los rechaza."""

    open_unit_of_work: UnitOfWorkFactory
    storage: FileStorage

    def __call__(self, project_id: UUID, *, owner_id: UUID) -> None:
        with self.open_unit_of_work() as work:
            if work.projects.lock_owned(project_id, owner_id) is None:
                raise NotFoundError(PROJECT_NOT_FOUND)
            for job in work.analysis_jobs.list_active_by_project(project_id):
                if job.status is JobStatus.RUNNING:
                    raise ConflictError("El proyecto tiene un análisis en curso")
                if job.queue_job_id is not None:
                    work.queue.withdraw(job.queue_job_id)
            unused_files = work.shared_files.release_by_project(project_id)
            work.projects.delete(project_id)
            work.commit()
        # Después de confirmar: si la transacción falla, los archivos siguen en su sitio.
        self.storage.delete_project(project_id)
        for file in unused_files:
            self.storage.delete_file(file.file_path)
