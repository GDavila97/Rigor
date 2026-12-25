from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from rigor.adapters.postgres.tables.bibliography import ReferenceResolutionRow, ReferenceRow
from rigor.domain.bibliography import FieldDifference, Reference, ReferenceResolution
from rigor.domain.validation import JsonObject


class PostgresReferenceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, reference: Reference) -> None:
        self._session.add(
            ReferenceRow(
                id=reference.id,
                document_version_id=reference.document_version_id,
                key=reference.key,
                original_text=reference.original_text,
                data_source=reference.data_source,
                title=reference.title,
                authors=list(reference.authors),
                year=reference.year,
                venue=reference.venue,
                volume=reference.volume,
                pages=reference.pages,
                doi=reference.doi,
                isbn=reference.isbn,
                url=reference.url,
                abstract=reference.abstract,
                type=reference.type,
            )
        )
        self._session.flush()

    def list_by_document_version(self, version_id: UUID) -> list[Reference]:
        rows = self._session.scalars(
            select(ReferenceRow)
            .where(ReferenceRow.document_version_id == version_id)
            .order_by(ReferenceRow.key, ReferenceRow.id)
        )
        return [
            Reference(
                id=row.id,
                document_version_id=row.document_version_id,
                key=row.key,
                original_text=row.original_text,
                data_source=row.data_source,
                title=row.title,
                authors=tuple(row.authors),
                year=row.year,
                venue=row.venue,
                volume=row.volume,
                pages=row.pages,
                doi=row.doi,
                isbn=row.isbn,
                url=row.url,
                abstract=row.abstract,
                type=row.type,
            )
            for row in rows
        ]

    def add_resolution(self, resolution: ReferenceResolution) -> None:
        self._session.add(
            ReferenceResolutionRow(
                id=resolution.id,
                reference_id=resolution.reference_id,
                status=resolution.status,
                provider=resolution.provider,
                external_id=resolution.external_id,
                match_score=resolution.match_score,
                found_record=resolution.found_record,
                differences=[_from_difference(item) for item in resolution.differences],
                retraction_status=resolution.retraction_status,
                retraction_date=resolution.retraction_date,
                published_version_doi=resolution.published_version_doi,
                resolved_at=resolution.resolved_at,
            )
        )
        self._session.flush()

    def get_resolution(self, reference_id: UUID) -> ReferenceResolution | None:
        row = self._session.scalar(
            select(ReferenceResolutionRow).where(
                ReferenceResolutionRow.reference_id == reference_id
            )
        )
        if row is None:
            return None
        return ReferenceResolution(
            id=row.id,
            reference_id=row.reference_id,
            status=row.status,
            provider=row.provider,
            external_id=row.external_id,
            match_score=row.match_score,
            found_record=row.found_record,
            differences=tuple(_to_difference(item) for item in row.differences),
            retraction_status=row.retraction_status,
            retraction_date=row.retraction_date,
            published_version_doi=row.published_version_doi,
            resolved_at=row.resolved_at,
        )


def _from_difference(difference: FieldDifference) -> JsonObject:
    return {
        "field": difference.field,
        "given": difference.given,
        "found": difference.found,
    }


def _to_difference(item: JsonObject) -> FieldDifference:
    return FieldDifference(field=str(item["field"]), given=item["given"], found=item["found"])
