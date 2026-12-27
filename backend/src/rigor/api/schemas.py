from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from rigor.application.access.links import IssuedLink
from rigor.domain.accounts import Invitation, InvitationStatus, UserAccount, UserRole
from rigor.domain.validation import utc_now


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class UserOutput(BaseModel):
    id: UUID
    name: str
    email: str
    role: UserRole
    active: bool
    created_at: datetime
    last_access_at: datetime | None

    @classmethod
    def of(cls, user: UserAccount) -> "UserOutput":
        return cls(
            id=user.id,
            name=user.name,
            email=user.email.value,
            role=user.role,
            active=user.is_active,
            created_at=user.created_at,
            last_access_at=user.last_access_at,
        )


class CurrentSessionOutput(BaseModel):
    user: UserOutput
    csrf_token: str


class InvitationOutput(BaseModel):
    id: UUID
    email: str
    role: UserRole
    status: InvitationStatus
    created_by: UUID
    expires_at: datetime

    @classmethod
    def of(cls, invitation: Invitation) -> "InvitationOutput":
        return cls(
            id=invitation.id,
            email=invitation.email.value,
            role=invitation.role,
            status=invitation.status(utc_now()),
            created_by=invitation.created_by,
            expires_at=invitation.expires_at,
        )


class LinkOutput(BaseModel):
    """El enlace solo se entrega aquí: después no se puede recuperar, solo generar otro."""

    url: str
    expires_at: datetime
    email_sent: bool

    @classmethod
    def of(cls, link: IssuedLink) -> "LinkOutput":
        return cls(url=link.url, expires_at=link.expires_at, email_sent=link.email_sent)


class IssuedInvitationOutput(BaseModel):
    invitation: InvitationOutput
    link: LinkOutput
