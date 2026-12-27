from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
from uuid import UUID

from sqlalchemy import CheckConstraint, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from rigor.adapters.postgres.tables.base import Base, Identified, enum_type, parent
from rigor.domain.accounts import ExternalProvider, UserRole

USER_ROLE = enum_type(UserRole, "user_role")


class UserAccountRow(Identified, Base):
    __tablename__ = "user_account"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)

    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str | None]
    role: Mapped[UserRole] = mapped_column(USER_ROLE)
    created_at: Mapped[datetime]
    last_access_at: Mapped[datetime | None]
    disabled_at: Mapped[datetime | None]


class ExternalIdentityRow(Identified, Base):
    __tablename__ = "external_identity"
    __table_args__ = (UniqueConstraint("provider", "provider_user_id"),)

    user_id: Mapped[UUID] = parent("user_account.id", index=True)
    provider: Mapped[ExternalProvider] = mapped_column(
        enum_type(ExternalProvider, "external_provider")
    )
    provider_user_id: Mapped[str]
    email_verified: Mapped[bool]
    linked_at: Mapped[datetime]


class InvitationRow(Identified, Base):
    __tablename__ = "invitation"
    __table_args__ = (
        Index(
            "uq_invitation_open_email",
            "email",
            unique=True,
            postgresql_where=text("used_at IS NULL AND revoked_at IS NULL"),
        ),
    )

    email: Mapped[str]
    role: Mapped[UserRole] = mapped_column(USER_ROLE)
    token_hash: Mapped[str] = mapped_column(unique=True)
    created_by: Mapped[UUID] = parent("user_account.id", index=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class SessionRow(Identified, Base):
    __tablename__ = "session"

    user_id: Mapped[UUID] = parent("user_account.id", index=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    user_agent: Mapped[str | None]
    created_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]


class PasswordResetRow(Identified, Base):
    __tablename__ = "password_reset"

    user_id: Mapped[UUID] = parent("user_account.id", unique=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]


class LoginThrottleRow(Base):
    __tablename__ = "login_throttle"

    key_hash: Mapped[str] = mapped_column(primary_key=True)
    failed_attempts: Mapped[int]
    last_attempt_at: Mapped[datetime]
    locked_until: Mapped[datetime | None]
