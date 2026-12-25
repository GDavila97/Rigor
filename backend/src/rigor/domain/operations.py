from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from rigor.domain.validation import (
    JsonObject,
    JsonValue,
    require,
    require_text,
    require_timezone,
    utc_now,
)


class ModelType(StrEnum):
    VERIFIER = "verifier"
    EMBEDDINGS = "embeddings"
    RERANKER = "reranker"
    LLM = "llm"


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalCacheEntry:
    id: UUID = field(default_factory=uuid4)
    provider: str
    query_key: str
    response: JsonValue
    fetched_at: datetime = field(default_factory=utc_now)
    expires_at: datetime

    def __post_init__(self) -> None:
        require_text("provider", self.provider)
        require_text("query_key", self.query_key)
        require_timezone("fetched_at", self.fetched_at)
        require_timezone("expires_at", self.expires_at)
        require(self.expires_at > self.fetched_at, "expires_at", "debe ser posterior a la consulta")


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelVersion:
    id: UUID = field(default_factory=uuid4)
    name: str
    type: ModelType
    version: str
    path: str | None = None
    metrics: JsonObject = field(default_factory=dict)
    is_active: bool = False
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_text("name", self.name)
        require_text("version", self.version)
        require_timezone("created_at", self.created_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class Setting:
    key: str
    value: JsonValue

    def __post_init__(self) -> None:
        require_text("key", self.key)
