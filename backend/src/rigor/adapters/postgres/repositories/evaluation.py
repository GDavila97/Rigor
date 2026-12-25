from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from rigor.adapters.postgres.tables.evaluation import (
    EvalDatasetRow,
    EvalExampleRow,
    EvalRunRow,
    TestDocumentRow,
)
from rigor.domain.evaluation import EvalDataset, EvalExample, EvalRun, TestDocument


class PostgresEvaluationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_dataset(self, dataset: EvalDataset) -> None:
        self._session.add(
            EvalDatasetRow(
                id=dataset.id,
                name=dataset.name,
                language=dataset.language,
                origin=dataset.origin,
                license=dataset.license,
                description=dataset.description,
            )
        )
        self._session.flush()

    def get_dataset(self, dataset_id: UUID) -> EvalDataset | None:
        row = self._session.get(EvalDatasetRow, dataset_id)
        if row is None:
            return None
        return EvalDataset(
            id=row.id,
            name=row.name,
            language=row.language,
            origin=row.origin,
            license=row.license,
            description=row.description,
        )

    def add_example(self, example: EvalExample) -> None:
        self._session.add(
            EvalExampleRow(
                id=example.id,
                dataset_id=example.dataset_id,
                claim=example.claim,
                passage=example.passage,
                expected_label=example.expected_label,
                annotator=example.annotator,
                notes=example.notes,
            )
        )
        self._session.flush()

    def list_examples(self, dataset_id: UUID) -> list[EvalExample]:
        rows = self._session.scalars(
            select(EvalExampleRow)
            .where(EvalExampleRow.dataset_id == dataset_id)
            .order_by(EvalExampleRow.id)
        )
        return [
            EvalExample(
                id=row.id,
                dataset_id=row.dataset_id,
                claim=row.claim,
                passage=row.passage,
                expected_label=row.expected_label,
                annotator=row.annotator,
                notes=row.notes,
            )
            for row in rows
        ]

    def add_run(self, run: EvalRun) -> None:
        self._session.add(
            EvalRunRow(
                id=run.id,
                dataset_id=run.dataset_id,
                model_version_id=run.model_version_id,
                metrics=run.metrics,
                ran_at=run.ran_at,
            )
        )
        self._session.flush()

    def list_runs(self, dataset_id: UUID) -> list[EvalRun]:
        rows = self._session.scalars(
            select(EvalRunRow)
            .where(EvalRunRow.dataset_id == dataset_id)
            .order_by(EvalRunRow.ran_at, EvalRunRow.id)
        )
        return [
            EvalRun(
                id=row.id,
                dataset_id=row.dataset_id,
                model_version_id=row.model_version_id,
                metrics=row.metrics,
                ran_at=row.ran_at,
            )
            for row in rows
        ]

    def add_test_document(self, document: TestDocument) -> None:
        self._session.add(
            TestDocumentRow(
                id=document.id,
                path=document.path,
                expected_answers=document.expected_answers,
            )
        )
        self._session.flush()

    def list_test_documents(self) -> list[TestDocument]:
        rows = self._session.scalars(select(TestDocumentRow).order_by(TestDocumentRow.path))
        return [
            TestDocument(id=row.id, path=row.path, expected_answers=row.expected_answers)
            for row in rows
        ]
