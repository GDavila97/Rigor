from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Computed, ForeignKey, false
from sqlalchemy.orm import Mapped, mapped_column

from rigor.adapters.postgres.tables.base import Base, Identified, enum_type, parent
from rigor.adapters.postgres.tables.verdicts import VERDICT_LABEL
from rigor.domain.reviews import ReviewStatus, ReviewTargetType
from rigor.domain.verdicts import VerdictLabel


class UserReviewRow(Identified, Base):
    __tablename__ = "user_review"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(verdict_id, reference_resolution_id, citation_id) = 1",
            name="exactly_one_target",
        ),
    )

    user_id: Mapped[UUID] = parent("user_account.id", index=True)
    target_type: Mapped[ReviewTargetType] = mapped_column(
        enum_type(ReviewTargetType, "review_target_type"),
        Computed(
            "CASE WHEN verdict_id IS NOT NULL THEN 'verdict'::review_target_type"
            " WHEN citation_id IS NOT NULL THEN 'citation'::review_target_type"
            " ELSE 'reference_resolution'::review_target_type END",
            persisted=True,
        ),
    )
    verdict_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("verdict.id", ondelete="CASCADE"), index=True
    )
    reference_resolution_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("reference_resolution.id", ondelete="CASCADE"), index=True
    )
    citation_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("citation.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[ReviewStatus] = mapped_column(enum_type(ReviewStatus, "review_status"))
    corrected_label: Mapped[VerdictLabel | None] = mapped_column(VERDICT_LABEL)
    note: Mapped[str | None]
    allows_training: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime]
