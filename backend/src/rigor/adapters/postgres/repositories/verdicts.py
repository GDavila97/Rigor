from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from rigor.adapters.postgres.tables.verdicts import (
    CombinedVerdictRow,
    VerdictRow,
    VerdictTraceRow,
)
from rigor.domain.values import StoragePath
from rigor.domain.verdicts import CombinedVerdict, Verdict, VerdictTrace


class PostgresVerdictRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, verdict: Verdict) -> None:
        self._session.add(
            VerdictRow(
                id=verdict.id,
                claim_id=verdict.claim_id,
                reference_id=verdict.reference_id,
                label=verdict.label,
                confidence=verdict.confidence,
                evidence_passage_id=verdict.evidence_passage_id,
                evidence_level=verdict.evidence_level,
                explanation=verdict.explanation,
                model_version_id=verdict.model_version_id,
                created_at=verdict.created_at,
            )
        )
        self._session.flush()

    def list_by_claim(self, claim_id: UUID) -> list[Verdict]:
        rows = self._session.scalars(
            select(VerdictRow)
            .where(VerdictRow.claim_id == claim_id)
            .order_by(VerdictRow.created_at, VerdictRow.id)
        )
        return [
            Verdict(
                id=row.id,
                claim_id=row.claim_id,
                reference_id=row.reference_id,
                label=row.label,
                confidence=row.confidence,
                evidence_passage_id=row.evidence_passage_id,
                evidence_level=row.evidence_level,
                explanation=row.explanation,
                model_version_id=row.model_version_id,
                created_at=row.created_at,
            )
            for row in rows
        ]

    def add_trace(self, trace: VerdictTrace) -> None:
        self._session.add(
            VerdictTraceRow(
                id=trace.id,
                verdict_id=trace.verdict_id,
                steps=list(trace.steps),
                candidates=list(trace.candidates),
                internals_path=trace.internals_path.value if trace.internals_path else None,
                layer_summary=list(trace.layer_summary),
            )
        )
        self._session.flush()

    def get_trace(self, verdict_id: UUID) -> VerdictTrace | None:
        row = self._session.scalar(
            select(VerdictTraceRow).where(VerdictTraceRow.verdict_id == verdict_id)
        )
        if row is None:
            return None
        return VerdictTrace(
            id=row.id,
            verdict_id=row.verdict_id,
            steps=tuple(row.steps),
            candidates=tuple(row.candidates),
            internals_path=StoragePath(row.internals_path) if row.internals_path else None,
            layer_summary=tuple(row.layer_summary),
        )

    def add_combined(self, verdict: CombinedVerdict) -> None:
        self._session.add(
            CombinedVerdictRow(
                id=verdict.id,
                citation_id=verdict.citation_id,
                label=verdict.label,
                rule=verdict.rule,
            )
        )
        self._session.flush()

    def get_combined(self, citation_id: UUID) -> CombinedVerdict | None:
        row = self._session.scalar(
            select(CombinedVerdictRow).where(CombinedVerdictRow.citation_id == citation_id)
        )
        if row is None:
            return None
        return CombinedVerdict(
            id=row.id, citation_id=row.citation_id, label=row.label, rule=row.rule
        )
