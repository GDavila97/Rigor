from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from rigor.adapters.postgres.tables.base import Base, Identified, parent
from rigor.adapters.postgres.tables.verdicts import VERDICT_LABEL
from rigor.domain.validation import JsonObject
from rigor.domain.verdicts import VerdictLabel

EVAL_SCHEMA = "eval"


class EvalDatasetRow(Identified, Base):
    __tablename__ = "eval_dataset"
    __table_args__ = {"schema": EVAL_SCHEMA}  # noqa: RUF012

    name: Mapped[str] = mapped_column(unique=True)
    language: Mapped[str]
    origin: Mapped[str]
    license: Mapped[str]
    description: Mapped[str | None]


class EvalExampleRow(Identified, Base):
    __tablename__ = "eval_example"
    __table_args__ = {"schema": EVAL_SCHEMA}  # noqa: RUF012

    dataset_id: Mapped[UUID] = parent(f"{EVAL_SCHEMA}.eval_dataset.id", index=True)
    claim: Mapped[str]
    passage: Mapped[str]
    expected_label: Mapped[VerdictLabel] = mapped_column(VERDICT_LABEL)
    annotator: Mapped[str | None]
    notes: Mapped[str | None]


class EvalRunRow(Identified, Base):
    __tablename__ = "eval_run"
    __table_args__ = {"schema": EVAL_SCHEMA}  # noqa: RUF012

    dataset_id: Mapped[UUID] = parent(f"{EVAL_SCHEMA}.eval_dataset.id", index=True)
    model_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("model_version.id", ondelete="RESTRICT"), index=True
    )
    metrics: Mapped[JsonObject]
    ran_at: Mapped[datetime]


class TestDocumentRow(Identified, Base):
    __tablename__ = "test_document"
    __table_args__ = {"schema": EVAL_SCHEMA}  # noqa: RUF012

    path: Mapped[str]
    expected_answers: Mapped[JsonObject]
