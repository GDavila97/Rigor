from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from rigor.domain.sources import EvidenceLevel
from rigor.domain.validation import (
    JsonObject,
    require_fraction,
    require_text,
    require_timezone,
    utc_now,
)
from rigor.domain.values import StoragePath


class VerdictLabel(StrEnum):
    SUPPORTS = "supports"
    PARTIALLY_SUPPORTS = "partially_supports"
    DOES_NOT_SUPPORT = "does_not_support"
    CONTRADICTS = "contradicts"
    INCONCLUSIVE = "inconclusive"


@dataclass(frozen=True, slots=True, kw_only=True)
class Verdict:
    id: UUID = field(default_factory=uuid4)
    claim_id: UUID
    reference_id: UUID
    label: VerdictLabel
    confidence: float
    evidence_passage_id: UUID | None = None
    evidence_level: EvidenceLevel
    explanation: str | None = None
    model_version_id: UUID
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_fraction("confidence", self.confidence)
        require_timezone("created_at", self.created_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class CombinedVerdict:
    id: UUID = field(default_factory=uuid4)
    citation_id: UUID
    label: VerdictLabel
    rule: str

    def __post_init__(self) -> None:
        require_text("rule", self.rule)


@dataclass(frozen=True, slots=True, kw_only=True)
class VerdictTrace:
    id: UUID = field(default_factory=uuid4)
    verdict_id: UUID
    steps: tuple[JsonObject, ...]
    candidates: tuple[JsonObject, ...] = ()
    internals_path: StoragePath | None = None
    layer_summary: tuple[JsonObject, ...] = ()
