from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from ipaddress import IPv4Address, IPv6Address
from uuid import UUID, uuid4

from rigor.domain.validation import require_text, require_timezone, utc_now
from rigor.domain.values import EmailAddress

MAX_NAME_LENGTH = 200


class UserRole(StrEnum):
    ADMIN = "admin"
    MEMBER = "member"


class ExternalProvider(StrEnum):
    GOOGLE = "google"
    GITHUB = "github"


@dataclass(frozen=True, slots=True, kw_only=True)
class UserAccount:
    id: UUID = field(default_factory=uuid4)
    name: str
    email: EmailAddress
    password_hash: str | None = field(default=None, repr=False)
    role: UserRole
    created_at: datetime = field(default_factory=utc_now)
    last_access_at: datetime | None = None

    def __post_init__(self) -> None:
        require_text("name", self.name, MAX_NAME_LENGTH)
        require_timezone("created_at", self.created_at)
        require_timezone("last_access_at", self.last_access_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalIdentity:
    id: UUID = field(default_factory=uuid4)
    user_id: UUID
    provider: ExternalProvider
    provider_user_id: str
    email_verified: bool
    linked_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_text("provider_user_id", self.provider_user_id)
        require_timezone("linked_at", self.linked_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class Invitation:
    id: UUID = field(default_factory=uuid4)
    email: EmailAddress
    role: UserRole
    token_hash: str = field(repr=False)
    created_by: UUID
    expires_at: datetime
    used_at: datetime | None = None

    def __post_init__(self) -> None:
        require_text("token_hash", self.token_hash)
        require_timezone("expires_at", self.expires_at)
        require_timezone("used_at", self.used_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    id: UUID = field(default_factory=uuid4)
    user_id: UUID
    token_hash: str = field(repr=False)
    expires_at: datetime
    ip: IPv4Address | IPv6Address | None = None
    user_agent: str | None = None
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_text("token_hash", self.token_hash)
        require_timezone("expires_at", self.expires_at)
        require_timezone("created_at", self.created_at)
