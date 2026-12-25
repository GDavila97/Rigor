from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from rigor.domain.validation import JsonObject, require_text, require_timezone, utc_now
from rigor.domain.verdicts import VerdictLabel


@dataclass(frozen=True, slots=True, kw_only=True)
class EvalDataset:
    id: UUID = field(default_factory=uuid4)
    name: str
    language: str
    origin: str
    license: str
    description: str | None = None

    def __post_init__(self) -> None:
        require_text("name", self.name)
        require_text("language", self.language)
        require_text("origin", self.origin)
        require_text("license", self.license)


@dataclass(frozen=True, slots=True, kw_only=True)
class EvalExample:
    id: UUID = field(default_factory=uuid4)
    dataset_id: UUID
    claim: str
    passage: str
    expected_label: VerdictLabel
    annotator: str | None = None
    notes: str | None = None

    def __post_init__(self) -> None:
        require_text("claim", self.claim)
        require_text("passage", self.passage)


@dataclass(frozen=True, slots=True, kw_only=True)
class EvalRun:
    id: UUID = field(default_factory=uuid4)
    dataset_id: UUID
    model_version_id: UUID
    metrics: JsonObject
    ran_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_timezone("ran_at", self.ran_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class TestDocument:
    id: UUID = field(default_factory=uuid4)
    path: str
    expected_answers: JsonObject

    def __post_init__(self) -> None:
        require_text("path", self.path)
