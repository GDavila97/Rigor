from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from rigor.application.access.credentials import PasswordPolicy
from rigor.application.access.events import SecurityEvent, record_event
from rigor.application.access.links import IssuedLink, LinkDelivery
from rigor.application.access.sessions import Client, OpenedSession, open_session
from rigor.domain.accounts import Invitation, InvitationStatus, UserAccount, UserRole
from rigor.domain.errors import ConflictError, NotFoundError
from rigor.domain.tokens import hash_token, new_token
from rigor.domain.validation import utc_now
from rigor.domain.values import EmailAddress
from rigor.ports.unit_of_work import UnitOfWorkFactory

# Igual para las inexistentes, vencidas, usadas y revocadas.
INVALID_INVITATION = "La invitación no es válida o ya venció"
INVITATION_NOT_FOUND = "No existe la invitación"


@dataclass(frozen=True, slots=True)
class CreateInvitation:
    open_unit_of_work: UnitOfWorkFactory
    links: LinkDelivery
    lifetime: timedelta

    def __call__(
        self, *, email: str, role: UserRole, created_by: UUID
    ) -> tuple[Invitation, IssuedLink]:
        token = new_token()
        invitation = Invitation(
            email=EmailAddress(email),
            role=role,
            token_hash=hash_token(token),
            created_by=created_by,
            expires_at=utc_now() + self.lifetime,
        )
        with self.open_unit_of_work() as work:
            if work.users.find_by_email(invitation.email) is not None:
                raise ConflictError("Ya existe una cuenta con ese correo")
            if work.invitations.lock_open_by_email(invitation.email) is not None:
                raise ConflictError("Ya hay una invitación para ese correo: se puede regenerar")
            work.invitations.add(invitation)
            work.commit()
        record_event(SecurityEvent.INVITATION_CREATED, created_by, invitation_id=invitation.id)
        return invitation, self.links.invitation(invitation.email, token, invitation.expires_at)


@dataclass(frozen=True, slots=True)
class RegenerateInvitation:
    """Cambia el enlace y el vencimiento. El enlace anterior deja de servir."""

    open_unit_of_work: UnitOfWorkFactory
    links: LinkDelivery
    lifetime: timedelta

    def __call__(self, invitation_id: UUID, *, actor_id: UUID) -> tuple[Invitation, IssuedLink]:
        token = new_token()
        with self.open_unit_of_work() as work:
            current = work.invitations.lock(invitation_id)
            if current is None:
                raise NotFoundError(INVITATION_NOT_FOUND)
            if work.users.find_by_email(current.email) is not None:
                raise ConflictError("Ya existe una cuenta con ese correo")
            opened = work.invitations.lock_open_by_email(current.email)
            if opened is not None and opened.id != current.id:
                raise ConflictError("Hay una invitación más reciente para ese correo")
            invitation = current.regenerate(hash_token(token), utc_now() + self.lifetime)
            work.invitations.update(invitation)
            work.commit()
        record_event(SecurityEvent.INVITATION_REGENERATED, actor_id, invitation_id=invitation.id)
        return invitation, self.links.invitation(invitation.email, token, invitation.expires_at)


@dataclass(frozen=True, slots=True)
class RevokeInvitation:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, invitation_id: UUID, *, actor_id: UUID) -> None:
        with self.open_unit_of_work() as work:
            invitation = work.invitations.lock(invitation_id)
            if invitation is None:
                raise NotFoundError(INVITATION_NOT_FOUND)
            work.invitations.update(invitation.revoke(utc_now()))
            work.commit()
        record_event(SecurityEvent.INVITATION_REVOKED, actor_id, invitation_id=invitation_id)


@dataclass(frozen=True, slots=True)
class ListInvitations:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self) -> list[Invitation]:
        with self.open_unit_of_work() as work:
            return work.invitations.list_all()


@dataclass(frozen=True, slots=True)
class ReadInvitation:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, token: str) -> Invitation:
        with self.open_unit_of_work() as work:
            invitation = work.invitations.find_by_token_hash(hash_token(token))
        if invitation is None or invitation.status(utc_now()) is not InvitationStatus.PENDING:
            raise NotFoundError(INVALID_INVITATION)
        return invitation


@dataclass(frozen=True, slots=True)
class AcceptInvitation:
    open_unit_of_work: UnitOfWorkFactory
    passwords: PasswordPolicy
    session_lifetime: timedelta

    def __call__(self, *, token: str, name: str, password: str, client: Client) -> OpenedSession:
        now = utc_now()
        with self.open_unit_of_work() as work:
            invitation = work.invitations.lock_by_token_hash(hash_token(token))
            if invitation is None or invitation.status(now) is not InvitationStatus.PENDING:
                raise NotFoundError(INVALID_INVITATION)
            user = UserAccount(
                name=name,
                email=invitation.email,
                password_hash=self.passwords.hash(password, invitation.email),
                role=invitation.role,
            )
            work.users.add(user)
            work.invitations.update(invitation.use(now))
            opened = open_session(work, user, client, self.session_lifetime, now)
            work.commit()
        record_event(SecurityEvent.INVITATION_USED, user.id, invitation_id=invitation.id)
        return opened
