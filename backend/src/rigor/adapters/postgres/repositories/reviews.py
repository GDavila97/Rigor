from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import InstrumentedAttribute, Session

from rigor.adapters.postgres.tables.reviews import UserReviewRow
from rigor.domain.reviews import ReviewTarget, ReviewTargetType, UserReview

TARGET_COLUMNS: dict[ReviewTargetType, InstrumentedAttribute[UUID | None]] = {
    ReviewTargetType.VERDICT: UserReviewRow.verdict_id,
    ReviewTargetType.REFERENCE_RESOLUTION: UserReviewRow.reference_resolution_id,
    ReviewTargetType.CITATION: UserReviewRow.citation_id,
}


class PostgresUserReviewRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, review: UserReview) -> None:
        row = UserReviewRow(
            id=review.id,
            user_id=review.user_id,
            status=review.status,
            corrected_label=review.corrected_label,
            note=review.note,
            allows_training=review.allows_training,
            created_at=review.created_at,
        )
        setattr(row, TARGET_COLUMNS[review.target.type].key, review.target.id)
        self._session.add(row)
        self._session.flush()

    def list_by_target(self, target: ReviewTarget) -> list[UserReview]:
        rows = self._session.scalars(
            select(UserReviewRow)
            .where(TARGET_COLUMNS[target.type] == target.id)
            .order_by(UserReviewRow.created_at, UserReviewRow.id)
        )
        return [
            UserReview(
                id=row.id,
                user_id=row.user_id,
                target=target,
                status=row.status,
                corrected_label=row.corrected_label,
                note=row.note,
                allows_training=row.allows_training,
                created_at=row.created_at,
            )
            for row in rows
        ]
