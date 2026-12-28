from collections.abc import AsyncIterator, Sequence
from datetime import datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict
from starlette.datastructures import UploadFile

from rigor.api.dependencies import Context, CurrentAccess, reject_query_parameters
from rigor.api.schemas import InputModel
from rigor.application.documents import GetDocument, ListDocuments, UploadDocument, UploadedFile
from rigor.application.extraction import (
    ConfirmExtraction,
    ExtractionState,
    GetExtraction,
    ListCitations,
    ListReferences,
    PageRequest,
    RepeatExtraction,
)
from rigor.application.uploads import DEFAULT_LIMITS, MEBIBYTE
from rigor.domain.bibliography import Reference, ReferenceDataSource, ReferenceType
from rigor.domain.citations import CitationStyle
from rigor.domain.errors import InvalidValueError
from rigor.domain.jobs import JobStatus
from rigor.domain.projects import (
    AnalysisLevel,
    DocumentFormat,
    DocumentStatus,
    ExtractionWarning,
)
from rigor.domain.values import RecordOrigin
from rigor.ports.extractor import ExtractionFailure
from rigor.ports.repositories import ListedCitation, ListedReference

# El documento, su .bib y lo que añade el formulario.
MAX_UPLOAD_BYTES = DEFAULT_LIMITS.max_bytes + DEFAULT_LIMITS.max_text_bytes + MEBIBYTE
UPLOAD_FIELDS = frozenset({"file", "references", "analysis_level"})
MAX_PAGE_SIZE = 200
FAILURE_MESSAGES = {
    ExtractionFailure.UNREADABLE: "El archivo está dañado o usa un formato no admitido",
    ExtractionFailure.TOO_COMPLEX: "El documento es demasiado grande o complejo",
    ExtractionFailure.NO_TEXT: "El documento no contiene texto; un PDF escaneado no se puede leer",
    ExtractionFailure.SERVICE_BUSY: "GROBID está ocupado",
    ExtractionFailure.SERVICE_TIMEOUT: "GROBID no terminó de leer el PDF a tiempo",
    ExtractionFailure.SERVICE_UNAVAILABLE: "GROBID no responde; hace falta para leer un PDF",
}
DEFAULT_FAILURE_MESSAGE = "Ocurrió un error inesperado al leer el documento"

router = APIRouter(tags=["documents"])
strict = [Depends(reject_query_parameters)]


class UploadForm(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    file: UploadFile
    references: UploadFile | None = None
    analysis_level: AnalysisLevel = AnalysisLevel.STANDARD


class DocumentOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    number: int
    file_name: str
    format: DocumentFormat
    analysis_level: AnalysisLevel
    status: DocumentStatus
    created_at: datetime


class ExtractionErrorOutput(BaseModel):
    code: str
    message: str


class ExtractionJobOutput(BaseModel):
    status: JobStatus
    progress: int
    error: ExtractionErrorOutput | None
    started_at: datetime | None
    finished_at: datetime | None


class ExtractionTotalsOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    citations: int
    linked_citations: int
    unlinked_citations: int
    references: int
    uncited_references: int
    confidence: float | None


class ExtractionOutput(BaseModel):
    document_status: DocumentStatus
    job: ExtractionJobOutput | None
    warnings: list[ExtractionWarning]
    totals: ExtractionTotalsOutput | None


class LinkOutput(BaseModel):
    reference_id: UUID
    reference_key: str
    confidence: float
    origin: RecordOrigin


class CitationOutput(BaseModel):
    id: UUID
    page: int | None
    paragraph: int | None
    start: int
    end: int
    sentence: str
    marker: str
    style: CitationStyle
    is_quotation: bool
    quoted_text: str | None
    cited_page: str | None
    missing_keys: list[str]
    links: list[LinkOutput]
    corrected_at: datetime | None
    dismissed_at: datetime | None


class ReferenceOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    position: int
    key: str
    original_text: str | None
    data_source: ReferenceDataSource
    title: str | None
    authors: list[str]
    year: int | None
    venue: str | None
    volume: str | None
    pages: str | None
    doi: str | None
    isbn: str | None
    url: str | None
    type: ReferenceType
    corrected_at: datetime | None
    dismissed_at: datetime | None


class ListedReferenceOutput(ReferenceOutput):
    citation_count: int


class PageOutput[Item](BaseModel):
    items: Sequence[Item]
    total: int


class PageQuery(InputModel):
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0
    dismissed: bool = False

    def to_request(self) -> PageRequest:
        return PageRequest(limit=self.limit, offset=self.offset, dismissed=self.dismissed)


async def read_upload(request: Request) -> AsyncIterator[UploadForm]:
    """Lee el formulario aquí y no como parámetro: así nada se recibe antes de autenticar."""
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise InvalidValueError("file", "es obligatorio, como formulario multipart")
    async with request.form(max_files=2, max_fields=1) as form:
        names = [name for name, _value in form.multi_items()]
        for name in names:
            if name not in UPLOAD_FIELDS:
                raise InvalidValueError("body", "contiene un campo que no se reconoce")
            if names.count(name) > 1:
                raise InvalidValueError(name, "se envió más de una vez")
        yield _read_form(dict(form))


def _read_form(values: dict[str, UploadFile | str]) -> UploadForm:
    document, references = values.get("file"), values.get("references")
    if not isinstance(document, UploadFile):
        raise InvalidValueError("file", "es obligatorio")
    if references is not None and not isinstance(references, UploadFile):
        raise InvalidValueError("references", "debe ser un archivo .bib")
    level = values.get("analysis_level", AnalysisLevel.STANDARD)
    if level not in set(AnalysisLevel):
        raise InvalidValueError("analysis_level", "no es válido")
    return UploadForm(
        file=document, references=references, analysis_level=AnalysisLevel(str(level))
    )


@router.post(
    "/projects/{project_id}/documents",
    status_code=HTTPStatus.CREATED,
    dependencies=strict,
    max_body_size=MAX_UPLOAD_BYTES,
)
def upload_document(
    project_id: UUID,
    access: CurrentAccess,
    context: Context,
    form: Annotated[UploadForm, Depends(read_upload)],
) -> DocumentOutput:
    version = UploadDocument(context.container.open_unit_of_work, context.container.storage)(
        project_id=project_id,
        owner_id=access.user.id,
        document=_uploaded(form.file),
        bibliography=_uploaded(form.references) if form.references else None,
        analysis_level=form.analysis_level,
    )
    return DocumentOutput.model_validate(version)


@router.get("/projects/{project_id}/documents", dependencies=strict)
def list_documents(
    project_id: UUID, access: CurrentAccess, context: Context
) -> list[DocumentOutput]:
    versions = ListDocuments(context.container.open_unit_of_work)(
        project_id, owner_id=access.user.id
    )
    return [DocumentOutput.model_validate(version) for version in versions]


@router.get("/documents/{document_id}", dependencies=strict)
def read_document(document_id: UUID, access: CurrentAccess, context: Context) -> DocumentOutput:
    version = GetDocument(context.container.open_unit_of_work)(document_id, owner_id=access.user.id)
    return DocumentOutput.model_validate(version)


@router.get("/documents/{document_id}/extraction", dependencies=strict)
def read_extraction(document_id: UUID, access: CurrentAccess, context: Context) -> ExtractionOutput:
    state = GetExtraction(context.container.open_unit_of_work)(document_id, owner_id=access.user.id)
    return _describe_extraction(state)


@router.post(
    "/documents/{document_id}/extraction", status_code=HTTPStatus.ACCEPTED, dependencies=strict
)
def repeat_extraction(
    document_id: UUID, access: CurrentAccess, context: Context
) -> ExtractionOutput:
    RepeatExtraction(context.container.open_unit_of_work)(document_id, owner_id=access.user.id)
    return read_extraction(document_id, access, context)


@router.post("/documents/{document_id}/confirmation", dependencies=strict)
def confirm_extraction(
    document_id: UUID, access: CurrentAccess, context: Context
) -> ExtractionOutput:
    ConfirmExtraction(context.container.open_unit_of_work)(document_id, owner_id=access.user.id)
    return read_extraction(document_id, access, context)


@router.get("/documents/{document_id}/citations")
def list_citations(
    document_id: UUID, access: CurrentAccess, context: Context, page: Annotated[PageQuery, Query()]
) -> PageOutput[CitationOutput]:
    found = ListCitations(context.container.open_unit_of_work)(
        document_id, owner_id=access.user.id, page=page.to_request()
    )
    return PageOutput(items=[_describe_citation(item) for item in found.items], total=found.total)


@router.get("/documents/{document_id}/references")
def list_references(
    document_id: UUID, access: CurrentAccess, context: Context, page: Annotated[PageQuery, Query()]
) -> PageOutput[ListedReferenceOutput]:
    found = ListReferences(context.container.open_unit_of_work)(
        document_id, owner_id=access.user.id, page=page.to_request()
    )
    return PageOutput(items=[_describe_listed(item) for item in found.items], total=found.total)


def _uploaded(file: UploadFile) -> UploadedFile:
    return UploadedFile(name=file.filename or "", content=file.file)


def _describe_extraction(state: ExtractionState) -> ExtractionOutput:
    job = state.job
    return ExtractionOutput(
        document_status=state.document.status,
        job=ExtractionJobOutput(
            status=job.status,
            progress=job.progress,
            error=_describe_failure(job.error) if job.error else None,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )
        if job
        else None,
        warnings=list(state.document.extraction_warnings),
        totals=ExtractionTotalsOutput.model_validate(state.totals) if state.totals else None,
    )


def _describe_failure(code: str) -> ExtractionErrorOutput:
    messages = {failure.value: message for failure, message in FAILURE_MESSAGES.items()}
    return ExtractionErrorOutput(code=code, message=messages.get(code, DEFAULT_FAILURE_MESSAGE))


def _describe_citation(item: ListedCitation) -> CitationOutput:
    citation = item.citation
    return CitationOutput(
        id=citation.id,
        page=citation.page,
        paragraph=citation.paragraph,
        start=citation.span.start,
        end=citation.span.end,
        sentence=citation.sentence,
        marker=citation.marker,
        style=citation.style,
        is_quotation=citation.is_quotation,
        quoted_text=citation.quoted_text,
        cited_page=citation.cited_page,
        missing_keys=list(citation.missing_keys),
        links=[
            LinkOutput(
                reference_id=listed.link.reference_id,
                reference_key=listed.reference_key,
                confidence=listed.link.confidence,
                origin=listed.link.origin,
            )
            for listed in item.links
        ],
        corrected_at=citation.corrected_at,
        dismissed_at=citation.dismissed_at,
    )


def describe_reference(reference: Reference) -> ReferenceOutput:
    return ReferenceOutput.model_validate(reference)


def _describe_listed(item: ListedReference) -> ListedReferenceOutput:
    described = describe_reference(item.reference)
    return ListedReferenceOutput(**described.model_dump(), citation_count=item.citation_count)
