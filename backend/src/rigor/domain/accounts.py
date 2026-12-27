from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from ipaddress import IPv4Address, IPv6Address
from typing import Self
from uuid import UUID, uuid4

from rigor.domain.errors import ConflictError
from rigor.domain.validation import require_text, require_timezone, utc_now
from rigor.domain.values import EmailAddress

MAX_NAME_LENGTH = 200
MAX_USER_AGENT_LENGTH = 300
# Evita una escritura en la base por cada petición.
ACTIVITY_PRECISION = timedelta(minutes=1)


class UserRole(StrEnum):
    ADMIN = "admin"
    MEMBER = "member"


class ExternalProvider(StrEnum):
    GOOGLE = "google"
    GITHUB = "github"


class InvitationStatus(StrEnum):
    PENDING = "pending"
    USED = "used"
    REVOKED = "revoked"
    EXPIRED = "expired"


@dataclass(frozen=True, slots=True, kw_only=True)
class UserAccount:
    id: UUID = field(default_factory=uuid4)
    name: str
    email: EmailAddress
    password_hash: str | None = field(default=None, repr=False)
    role: UserRole
    created_at: datetime = field(default_factory=utc_now)
    last_access_at: datetime | None = None
    disabled_at: datetime | None = None

    def __post_init__(self) -> None:
        require_text("name", self.name, MAX_NAME_LENGTH)
        require_timezone("created_at", self.created_at)
        require_timezone("last_access_at", self.last_access_at)
        require_timezone("disabled_at", self.disabled_at)

    @property
    def is_active(self) -> bool:
        return self.disabled_at is None

    @property
    def is_active_admin(self) -> bool:
        return self.is_active and self.role is UserRole.ADMIN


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
    revoked_at: datetime | None = None

    def __post_init__(self) -> None:
        require_text("token_hash", self.token_hash)
        require_timezone("expires_at", self.expires_at)
        require_timezone("used_at", self.used_at)
        require_timezone("revoked_at", self.revoked_at)

    def status(self, now: datetime) -> InvitationStatus:
        if self.used_at is not None:
            return InvitationStatus.USED
        if self.revoked_at is not None:
            return InvitationStatus.REVOKED
        return InvitationStatus.PENDING if now < self.expires_at else InvitationStatus.EXPIRED

    def use(self, now: datetime) -> Self:
        if self.status(now) is not InvitationStatus.PENDING:
            raise ConflictError("La invitación ya no está vigente")
        return replace(self, used_at=now)

    def revoke(self, now: datetime) -> Self:
        self._require_unused()
        return replace(self, revoked_at=now)

    def regenerate(self, token_hash: str, expires_at: datetime) -> Self:
        self._require_unused()
        return replace(self, token_hash=token_hash, expires_at=expires_at, revoked_at=None)

    def _require_unused(self) -> None:
        if self.used_at is not None:
            raise ConflictError("La invitación ya se usó")


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    id: UUID = field(default_factory=uuid4)
    user_id: UUID
    token_hash: str = field(repr=False)
    expires_at: datetime
    ip: IPv4Address | IPv6Address | None = None
    user_agent: str | None = None
    created_at: datetime = field(default_factory=utc_now)
    last_seen_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_text("token_hash", self.token_hash)
        require_timezone("expires_at", self.expires_at)
        require_timezone("created_at", self.created_at)
        require_timezone("last_seen_at", self.last_seen_at)

    def is_valid(self, now: datetime, idle_limit: timedelta) -> bool:
        return now < self.expires_at and now < self.last_seen_at + idle_limit

    def needs_touch(self, now: datetime) -> bool:
        return now - self.last_seen_at >= ACTIVITY_PRECISION


@dataclass(frozen=True, slots=True, kw_only=True)
class PasswordReset:
    """Hay como máximo uno por usuario, y se borra al usarlo."""

    id: UUID = field(default_factory=uuid4)
    user_id: UUID
    token_hash: str = field(repr=False)
    expires_at: datetime

    def __post_init__(self) -> None:
        require_text("token_hash", self.token_hash)
        require_timezone("expires_at", self.expires_at)

    def is_valid(self, now: datetime) -> bool:
        return now < self.expires_at
