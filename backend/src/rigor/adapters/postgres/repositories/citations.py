from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, and_, case, delete, exists, func, not_, select, update
from sqlalchemy.orm import Session

from rigor.adapters.postgres.repositories.filters import is_dismissed
from rigor.adapters.postgres.tables.bibliography import ReferenceRow
from rigor.adapters.postgres.tables.citations import (
    CitationReferenceRow,
    CitationRow,
    ClaimRow,
    SpecialCheckRow,
)
from rigor.domain.citations import Citation, CitationReference, Claim, SpecialCheck
from rigor.domain.values import TextSpan
from rigor.ports.repositories import ExtractionTotals, ListedCitation, ListedLink, Page


class PostgresCitationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, citation: Citation) -> None:
        self._session.add(CitationRow(id=citation.id, **_citation_values(citation)))
        self._session.flush()

    def add_many(self, citations: Sequence[Citation]) -> None:
        self._session.add_all(
            CitationRow(id=item.id, **_citation_values(item)) for item in citations
        )
        self._session.flush()

    def get(self, version_id: UUID, citation_id: UUID) -> Citation | None:
        row = self._session.scalar(
            select(CitationRow).where(
                CitationRow.id == citation_id, CitationRow.document_version_id == version_id
            )
        )
        return _to_citation(row) if row else None

    def update_many(self, citations: Sequence[Citation]) -> None:
        if citations:
            self._session.execute(
                update(CitationRow),
                [{"id": item.id, **_citation_values(item)} for item in citations],
            )

    def delete_many(self, citation_ids: Sequence[UUID]) -> None:
        self._session.execute(delete(CitationRow).where(CitationRow.id.in_(citation_ids)))

    def list_by_document_version(self, version_id: UUID) -> list[Citation]:
        rows = self._session.scalars(
            select(CitationRow)
            .where(CitationRow.document_version_id == version_id)
            .order_by(CitationRow.start_offset, CitationRow.id)
        )
        return [_to_citation(row) for row in rows]

    def list_page(
        self, version_id: UUID, *, dismissed: bool, limit: int, offset: int
    ) -> Page[ListedCitation]:
        matching = (
            CitationRow.document_version_id == version_id,
            is_dismissed(CitationRow.dismissed_at, dismissed),
        )
        rows = self._session.scalars(
            select(CitationRow)
            .where(*matching)
            .order_by(CitationRow.start_offset, CitationRow.id)
            .limit(limit)
            .offset(offset)
        ).all()
        links: dict[UUID, list[ListedLink]] = {row.id: [] for row in rows}
        found = self._session.execute(
            select(CitationReferenceRow, ReferenceRow.key)
            .join(ReferenceRow, ReferenceRow.id == CitationReferenceRow.reference_id)
            .where(
                CitationReferenceRow.citation_id.in_(links.keys()),
                ReferenceRow.dismissed_at.is_(None),
            )
            .order_by(CitationReferenceRow.position)
        )
        for row, key in found:
            links[row.citation_id].append(ListedLink(_to_link(row), key))
        total = self._session.scalar(select(func.count(CitationRow.id)).where(*matching))
        return Page(
            items=tuple(ListedCitation(_to_citation(row), tuple(links[row.id])) for row in rows),
            total=total or 0,
        )

    def add_reference(self, link: CitationReference) -> None:
        self.add_references([link])

    def add_references(self, links: Sequence[CitationReference]) -> None:
        self._session.add_all(
            CitationReferenceRow(
                citation_id=link.citation_id,
                reference_id=link.reference_id,
                position=link.position,
                confidence=link.confidence,
                origin=link.origin,
            )
            for link in links
        )
        self._session.flush()

    def remove_reference(self, citation_id: UUID, reference_id: UUID) -> bool:
        removed = self._session.scalar(
            delete(CitationReferenceRow)
            .where(
                CitationReferenceRow.citation_id == citation_id,
                CitationReferenceRow.reference_id == reference_id,
            )
            .returning(CitationReferenceRow.reference_id)
        )
        return removed is not None

    def remove_all_references(self, citation_ids: Sequence[UUID]) -> None:
        self._session.execute(
            delete(CitationReferenceRow).where(CitationReferenceRow.citation_id.in_(citation_ids))
        )

    def list_references(self, citation_id: UUID) -> list[CitationReference]:
        rows = self._session.scalars(
            select(CitationReferenceRow)
            .where(CitationReferenceRow.citation_id == citation_id)
            .order_by(CitationReferenceRow.position)
        )
        return [_to_link(row) for row in rows]

    def list_references_by_document_version(self, version_id: UUID) -> list[CitationReference]:
        rows = self._session.scalars(
            select(CitationReferenceRow)
            .join(CitationRow, CitationRow.id == CitationReferenceRow.citation_id)
            .where(CitationRow.document_version_id == version_id)
            .order_by(CitationReferenceRow.citation_id, CitationReferenceRow.position)
        )
        return [_to_link(row) for row in rows]

    def count_extracted(self, version_id: UUID) -> ExtractionTotals:
        links = func.count(ReferenceRow.id)
        missing = func.jsonb_array_length(CitationRow.missing_keys)
        scored = (
            select(
                and_(links > 0, missing == 0).label("is_linked"),
                case(
                    (CitationRow.corrected_at.is_not(None), 1.0),
                    else_=func.coalesce(func.sum(_link_confidence()), 0.0)
                    / func.greatest(links + missing, 1),
                ).label("confidence"),
            )
            .select_from(CitationRow)
            .outerjoin(CitationReferenceRow, CitationReferenceRow.citation_id == CitationRow.id)
            .outerjoin(
                ReferenceRow,
                and_(
                    ReferenceRow.id == CitationReferenceRow.reference_id,
                    ReferenceRow.dismissed_at.is_(None),
                ),
            )
            .where(
                CitationRow.document_version_id == version_id, CitationRow.dismissed_at.is_(None)
            )
            .group_by(CitationRow.id)
            .subquery()
        )
        citations, linked, confidence = self._session.execute(
            select(
                func.count(),
                func.count().filter(scored.c.is_linked),
                func.avg(scored.c.confidence),
            ).select_from(scored)
        ).one()
        is_cited = (
            exists()
            .where(CitationReferenceRow.reference_id == ReferenceRow.id)
            .where(CitationRow.id == CitationReferenceRow.citation_id)
            .where(CitationRow.dismissed_at.is_(None))
        )
        references, uncited = self._session.execute(
            select(func.count(), func.count().filter(not_(is_cited)))
            .select_from(ReferenceRow)
            .where(
                ReferenceRow.document_version_id == version_id, ReferenceRow.dismissed_at.is_(None)
            )
        ).one()
        return ExtractionTotals(
            citations=citations,
            linked_citations=linked,
            references=references,
            uncited_references=uncited,
            confidence=None if confidence is None else float(confidence),
        )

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


def _link_confidence() -> ColumnElement[float]:
    """La de los enlaces a referencias descartadas no cuenta."""
    return case((ReferenceRow.id.is_not(None), CitationReferenceRow.confidence), else_=0.0)


def _citation_values(citation: Citation) -> dict[str, object]:
    return {
        "document_version_id": citation.document_version_id,
        "page": citation.page,
        "paragraph": citation.paragraph,
        "start_offset": citation.span.start,
        "end_offset": citation.span.end,
        "sentence": citation.sentence,
        "marker": citation.marker,
        "style": citation.style,
        "quoted_text": citation.quoted_text,
        "cited_page": citation.cited_page,
        "missing_keys": list(citation.missing_keys),
        "corrected_at": citation.corrected_at,
        "dismissed_at": citation.dismissed_at,
    }


def _to_citation(row: CitationRow) -> Citation:
    return Citation(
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
        missing_keys=tuple(row.missing_keys),
        corrected_at=row.corrected_at,
        dismissed_at=row.dismissed_at,
    )


def _to_link(row: CitationReferenceRow) -> CitationReference:
    return CitationReference(
        citation_id=row.citation_id,
        reference_id=row.reference_id,
        position=row.position,
        confidence=row.confidence,
        origin=row.origin,
    )
