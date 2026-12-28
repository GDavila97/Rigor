from dataclasses import dataclass
from uuid import UUID

from rigor.application.analysis_jobs import DOCUMENT_NOT_FOUND, enqueue_job
from rigor.domain.errors import ConflictError, NotFoundError
from rigor.domain.jobs import AnalysisJob, JobType
from rigor.domain.projects import DocumentVersion
from rigor.ports.job_queue import QueueName
from rigor.ports.repositories import ExtractionTotals, ListedCitation, ListedReference, Page
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory

EXTRACTION_TASK = "extraction"


@dataclass(frozen=True, slots=True, kw_only=True)
class ExtractionState:
    document: DocumentVersion
    job: AnalysisJob | None
    totals: ExtractionTotals | None


@dataclass(frozen=True, slots=True)
class GetExtraction:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, version_id: UUID, *, owner_id: UUID) -> ExtractionState:
        with self.open_unit_of_work() as work:
            version = work.document_versions.find_owned(version_id, owner_id)
            if version is None:
                raise NotFoundError(DOCUMENT_NOT_FOUND)
            return ExtractionState(
                document=version,
                job=work.analysis_jobs.find_latest(version_id, JobType.EXTRACTION),
                totals=work.citations.count_extracted(version_id)
                if version.extracted_text_path
                else None,
            )


@dataclass(frozen=True, slots=True)
class RepeatExtraction:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, version_id: UUID, *, owner_id: UUID) -> None:
        with self.open_unit_of_work() as work:
            lock_document(work, version_id, owner_id).require_extractable()
            _require_idle(work, version_id)
            enqueue_job(work, version_id, JobType.EXTRACTION, EXTRACTION_TASK, QueueName.CPU)
            work.commit()


@dataclass(frozen=True, slots=True)
class ConfirmExtraction:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, version_id: UUID, *, owner_id: UUID) -> None:
        with self.open_unit_of_work() as work:
            version = lock_document(work, version_id, owner_id)
            _require_idle(work, version_id)
            work.document_versions.update(version.confirmed())
            work.commit()


@dataclass(frozen=True, slots=True, kw_only=True)
class PageRequest:
    limit: int
    offset: int
    dismissed: bool


@dataclass(frozen=True, slots=True)
class ListCitations:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(
        self, version_id: UUID, *, owner_id: UUID, page: PageRequest
    ) -> Page[ListedCitation]:
        with self.open_unit_of_work() as work:
            _require_owned(work, version_id, owner_id)
            return work.citations.list_page(
                version_id, dismissed=page.dismissed, limit=page.limit, offset=page.offset
            )


@dataclass(frozen=True, slots=True)
class ListReferences:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(
        self, version_id: UUID, *, owner_id: UUID, page: PageRequest
    ) -> Page[ListedReference]:
        with self.open_unit_of_work() as work:
            _require_owned(work, version_id, owner_id)
            return work.references.list_page(
                version_id, dismissed=page.dismissed, limit=page.limit, offset=page.offset
            )


def lock_document(work: UnitOfWork, version_id: UUID, owner_id: UUID) -> DocumentVersion:
    version = work.document_versions.lock_owned(version_id, owner_id)
    if version is None:
        raise NotFoundError(DOCUMENT_NOT_FOUND)
    return version


def _require_owned(work: UnitOfWork, version_id: UUID, owner_id: UUID) -> None:
    if work.document_versions.find_owned(version_id, owner_id) is None:
        raise NotFoundError(DOCUMENT_NOT_FOUND)


def _require_idle(work: UnitOfWork, version_id: UUID) -> None:
    job = work.analysis_jobs.find_latest(version_id, JobType.EXTRACTION)
    if job is not None and job.is_active:
        raise ConflictError("El documento tiene una extracción en curso")
