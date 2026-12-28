from uuid import UUID

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.orm import Session

from rigor.adapters.postgres.tables.projects import (
    DocumentVersionRow,
    ProjectRow,
    ReferenceFileRow,
)
from rigor.domain.projects import (
    DocumentVersion,
    ExtractionWarning,
    Project,
    ReferenceFile,
)
from rigor.domain.values import Sha256, StoragePath


class PostgresProjectRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, project: Project) -> None:
        self._session.add(
            ProjectRow(
                id=project.id,
                name=project.name,
                description=project.description,
                owner_id=project.owner_id,
                status=project.status,
                created_at=project.created_at,
                updated_at=project.updated_at,
            )
        )
        self._session.flush()

    def find_owned(self, project_id: UUID, owner_id: UUID) -> Project | None:
        row = self._session.scalar(_owned(project_id, owner_id))
        return _to_project(row) if row else None

    def lock_owned(self, project_id: UUID, owner_id: UUID) -> Project | None:
        row = self._session.scalar(
            _owned(project_id, owner_id).with_for_update(),
            execution_options={"populate_existing": True},
        )
        return _to_project(row) if row else None

    def update(self, project: Project) -> None:
        self._session.execute(
            update(ProjectRow)
            .where(ProjectRow.id == project.id)
            .values(
                name=project.name,
                description=project.description,
                status=project.status,
                updated_at=project.updated_at,
            )
        )

    def list_by_owner(self, owner_id: UUID) -> list[Project]:
        rows = self._session.scalars(
            select(ProjectRow)
            .where(ProjectRow.owner_id == owner_id)
            .order_by(ProjectRow.created_at.desc(), ProjectRow.id)
        )
        return [_to_project(row) for row in rows]

    def delete(self, project_id: UUID) -> None:
        self._session.execute(delete(ProjectRow).where(ProjectRow.id == project_id))


class PostgresDocumentVersionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, version: DocumentVersion) -> None:
        self._session.add(
            DocumentVersionRow(
                id=version.id,
                project_id=version.project_id,
                number=version.number,
                file_name=version.file_name,
                format=version.format,
                sha256=version.sha256.value,
                file_path=version.file_path.value,
                analysis_level=version.analysis_level,
                status=version.status,
                extracted_text_path=_path_value(version.extracted_text_path),
                extraction_warnings=list(version.extraction_warnings),
                created_at=version.created_at,
            )
        )
        self._session.flush()

    def get(self, version_id: UUID) -> DocumentVersion | None:
        row = self._session.get(DocumentVersionRow, version_id)
        return _to_version(row) if row else None

    def lock(self, version_id: UUID) -> DocumentVersion | None:
        row = self._session.get(
            DocumentVersionRow, version_id, with_for_update=True, populate_existing=True
        )
        return _to_version(row) if row else None

    def find_owned(self, version_id: UUID, owner_id: UUID) -> DocumentVersion | None:
        row = self._session.scalar(_owned_version(version_id, owner_id))
        return _to_version(row) if row else None

    def lock_owned(self, version_id: UUID, owner_id: UUID) -> DocumentVersion | None:
        row = self._session.scalar(
            _owned_version(version_id, owner_id).with_for_update(of=DocumentVersionRow),
            execution_options={"populate_existing": True},
        )
        return _to_version(row) if row else None

    def list_by_project(self, project_id: UUID) -> list[DocumentVersion]:
        rows = self._session.scalars(
            select(DocumentVersionRow)
            .where(DocumentVersionRow.project_id == project_id)
            .order_by(DocumentVersionRow.number.desc())
        )
        return [_to_version(row) for row in rows]

    def update(self, version: DocumentVersion) -> None:
        row = self._session.get_one(DocumentVersionRow, version.id)
        row.status = version.status
        row.extracted_text_path = _path_value(version.extracted_text_path)
        row.extraction_warnings = list(version.extraction_warnings)
        self._session.flush()

    def next_number(self, project_id: UUID) -> int:
        last = self._session.scalar(
            select(func.max(DocumentVersionRow.number)).where(
                DocumentVersionRow.project_id == project_id
            )
        )
        return (last or 0) + 1

    def add_reference_file(self, file: ReferenceFile) -> None:
        self._session.add(
            ReferenceFileRow(
                id=file.id,
                document_version_id=file.document_version_id,
                source=file.source,
                file_path=file.file_path.value,
                sha256=file.sha256.value,
                created_at=file.created_at,
            )
        )
        self._session.flush()

    def list_reference_files(self, version_id: UUID) -> list[ReferenceFile]:
        rows = self._session.scalars(
            select(ReferenceFileRow)
            .where(ReferenceFileRow.document_version_id == version_id)
            .order_by(ReferenceFileRow.created_at, ReferenceFileRow.id)
        )
        return [
            ReferenceFile(
                id=row.id,
                document_version_id=row.document_version_id,
                source=row.source,
                file_path=StoragePath(row.file_path),
                sha256=Sha256(row.sha256),
                created_at=row.created_at,
            )
            for row in rows
        ]


def _owned(project_id: UUID, owner_id: UUID) -> Select[ProjectRow]:
    return select(ProjectRow).where(ProjectRow.id == project_id, ProjectRow.owner_id == owner_id)


def _owned_version(version_id: UUID, owner_id: UUID) -> Select[DocumentVersionRow]:
    return (
        select(DocumentVersionRow)
        .join(ProjectRow, ProjectRow.id == DocumentVersionRow.project_id)
        .where(DocumentVersionRow.id == version_id, ProjectRow.owner_id == owner_id)
    )


def _path_value(path: StoragePath | None) -> str | None:
    return path.value if path else None


def _to_version(row: DocumentVersionRow) -> DocumentVersion:
    return DocumentVersion(
        id=row.id,
        project_id=row.project_id,
        number=row.number,
        file_name=row.file_name,
        format=row.format,
        sha256=Sha256(row.sha256),
        file_path=StoragePath(row.file_path),
        analysis_level=row.analysis_level,
        status=row.status,
        extracted_text_path=StoragePath(row.extracted_text_path)
        if row.extracted_text_path
        else None,
        extraction_warnings=tuple(ExtractionWarning(item) for item in row.extraction_warnings),
        created_at=row.created_at,
    )


def _to_project(row: ProjectRow) -> Project:
    return Project(
        id=row.id,
        name=row.name,
        description=row.description,
        owner_id=row.owner_id,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
