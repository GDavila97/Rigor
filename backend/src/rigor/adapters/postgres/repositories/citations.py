from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from rigor.adapters.postgres.tables.citations import (
    CitationReferenceRow,
    CitationRow,
    ClaimRow,
    SpecialCheckRow,
)
from rigor.domain.citations import Citation, CitationReference, Claim, SpecialCheck
from rigor.domain.values import TextSpan


class PostgresCitationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, citation: Citation) -> None:
        self._session.add(
            CitationRow(
                id=citation.id,
                document_version_id=citation.document_version_id,
                page=citation.page,
                paragraph=citation.paragraph,
                start_offset=citation.span.start,
                end_offset=citation.span.end,
                sentence=citation.sentence,
                marker=citation.marker,
                style=citation.style,
                quoted_text=citation.quoted_text,
                cited_page=citation.cited_page,
            )
        )
        self._session.flush()

    def list_by_document_version(self, version_id: UUID) -> list[Citation]:
        rows = self._session.scalars(
            select(CitationRow)
            .where(CitationRow.document_version_id == version_id)
            .order_by(CitationRow.start_offset, CitationRow.id)
        )
        return [
            Citation(
                id=row.id,
                document_version_id=row.document_version_id,
                page=row.page,
                paragraph=row.paragraph,
                span=TextSpan(row.start_offset, row.end_offset),
                sentence=row.sentence,
                marker=row.marker,
                style=row.style,
                quoted_text=row.quoted_text,
                cited_page=row.cited_page,
            )
            for row in rows
        ]

    def add_reference(self, link: CitationReference) -> None:
        self._session.add(
            CitationReferenceRow(
                citation_id=link.citation_id,
                reference_id=link.reference_id,
                position=link.position,
            )
        )
        self._session.flush()

    def list_references(self, citation_id: UUID) -> list[CitationReference]:
        rows = self._session.scalars(
            select(CitationReferenceRow)
            .where(CitationReferenceRow.citation_id == citation_id)
            .order_by(CitationReferenceRow.position)
        )
        return [
            CitationReference(
                citation_id=row.citation_id,
                reference_id=row.reference_id,
                position=row.position,
            )
            for row in rows
        ]

    def add_claim(self, claim: Claim) -> None:
        self._session.add(
            ClaimRow(
                id=claim.id,
                citation_id=claim.citation_id,
                position=claim.position,
                text=claim.text,
                figures=list(claim.figures),
            )
        )
        self._session.flush()

    def list_claims(self, citation_id: UUID) -> list[Claim]:
        rows = self._session.scalars(
            select(ClaimRow).where(ClaimRow.citation_id == citation_id).order_by(ClaimRow.position)
        )
        return [
            Claim(
                id=row.id,
                citation_id=row.citation_id,
                position=row.position,
                text=row.text,
                figures=tuple(row.figures),
            )
            for row in rows
        ]

    def add_special_check(self, check: SpecialCheck) -> None:
        self._session.add(
            SpecialCheckRow(
                id=check.id,
                claim_id=check.claim_id,
                type=check.type,
                expected=check.expected,
                found=check.found,
                result=check.result,
                page=check.page,
            )
        )
        self._session.flush()

    def list_special_checks(self, claim_id: UUID) -> list[SpecialCheck]:
        rows = self._session.scalars(
            select(SpecialCheckRow)
            .where(SpecialCheckRow.claim_id == claim_id)
            .order_by(SpecialCheckRow.id)
        )
        return [
            SpecialCheck(
                id=row.id,
                claim_id=row.claim_id,
                type=row.type,
                expected=row.expected,
                found=row.found,
                result=row.result,
                page=row.page,
            )
            for row in rows
        ]
