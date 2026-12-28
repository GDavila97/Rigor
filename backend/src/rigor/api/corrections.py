from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from rigor.api.dependencies import Context, CurrentAccess, reject_query_parameters
from rigor.api.documents import ReferenceOutput, describe_reference
from rigor.api.schemas import InputModel
from rigor.application.corrections import CorrectExtraction, ReferenceData
from rigor.domain.bibliography import ReferenceType

router = APIRouter(
    prefix="/documents/{document_id}",
    tags=["corrections"],
    dependencies=[Depends(reject_query_parameters)],
)


class LinkInput(InputModel):
    missing_key: str | None = None


class ReferenceInput(InputModel):
    title: str
    type: ReferenceType
    authors: tuple[str, ...] = ()
    year: int | None = None
    venue: str | None = None
    volume: str | None = None
    pages: str | None = None
    doi: str | None = None
    isbn: str | None = None
    url: str | None = None

    def to_data(self) -> ReferenceData:
        return ReferenceData(**self.model_dump())


def get_corrections(
    document_id: UUID, access: CurrentAccess, context: Context
) -> CorrectExtraction:
    return CorrectExtraction(context.container.open_unit_of_work, document_id, access.user.id)


Corrections = Annotated[CorrectExtraction, Depends(get_corrections)]


@router.put("/citations/{citation_id}/references/{reference_id}", status_code=HTTPStatus.NO_CONTENT)
def link_citation(
    citation_id: UUID,
    reference_id: UUID,
    corrections: Corrections,
    data: LinkInput | None = None,
) -> None:
    corrections.link(citation_id, reference_id, data.missing_key if data else None)


@router.delete(
    "/citations/{citation_id}/references/{reference_id}", status_code=HTTPStatus.NO_CONTENT
)
def unlink_citation(citation_id: UUID, reference_id: UUID, corrections: Corrections) -> None:
    corrections.unlink(citation_id, reference_id)


@router.put("/citations/{citation_id}/dismissal", status_code=HTTPStatus.NO_CONTENT)
def dismiss_citation(citation_id: UUID, corrections: Corrections) -> None:
    corrections.dismiss_citation(citation_id)


@router.delete("/citations/{citation_id}/dismissal", status_code=HTTPStatus.NO_CONTENT)
def restore_citation(citation_id: UUID, corrections: Corrections) -> None:
    corrections.restore_citation(citation_id)


@router.post("/references", status_code=HTTPStatus.CREATED)
def add_reference(data: ReferenceInput, corrections: Corrections) -> ReferenceOutput:
    return describe_reference(corrections.add_reference(data.to_data()))


@router.put("/references/{reference_id}")
def edit_reference(
    reference_id: UUID, data: ReferenceInput, corrections: Corrections
) -> ReferenceOutput:
    return describe_reference(corrections.edit_reference(reference_id, data.to_data()))


@router.put("/references/{reference_id}/dismissal", status_code=HTTPStatus.NO_CONTENT)
def dismiss_reference(reference_id: UUID, corrections: Corrections) -> None:
    corrections.dismiss_reference(reference_id)


@router.delete("/references/{reference_id}/dismissal", status_code=HTTPStatus.NO_CONTENT)
def restore_reference(reference_id: UUID, corrections: Corrections) -> None:
    corrections.restore_reference(reference_id)
