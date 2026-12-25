from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from rigor.domain.validation import require_timezone, utc_now
from rigor.domain.verdicts import VerdictLabel


class ReviewTargetType(StrEnum):
    VERDICT = "verdict"
    REFERENCE_RESOLUTION = "reference_resolution"
    CITATION = "citation"


class ReviewStatus(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    ALREADY_FIXED = "already_fixed"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewTarget:
    type: ReviewTargetType
    id: UUID


@dataclass(frozen=True, slots=True, kw_only=True)
class UserReview:
    id: UUID = field(default_factory=uuid4)
    user_id: UUID
    target: ReviewTarget
    status: ReviewStatus
    corrected_label: VerdictLabel | None = None
    note: str | None = None
    allows_training: bool = False
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_timezone("created_at", self.created_at)
