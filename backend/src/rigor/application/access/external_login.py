from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from rigor.application.access.events import SecurityEvent, record_event
from rigor.application.access.sessions import Client, OpenedSession, open_session
from rigor.domain.accounts import (
    MAX_NAME_LENGTH,
    ExternalIdentity,
    InvitationStatus,
    UserAccount,
)
from rigor.domain.errors import InvalidValueError
from rigor.domain.tokens import hash_token
from rigor.domain.validation import utc_now
from rigor.domain.values import EmailAddress
from rigor.ports.identity_provider import ProviderIdentity
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory


class RejectionReason(StrEnum):
    UNVERIFIED_EMAIL = "unverified_email"
    NOT_INVITED = "not_invited"


class ExternalLoginRejectedError(Exception):
    def __init__(self, reason: RejectionReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class _Entry:
    user: UserAccount
    linked: bool = False
    invitation_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class LogInWithProvider:
    """Entra quien ya tiene cuenta, o una invitación vigente, para su correo verificado."""

    open_unit_of_work: UnitOfWorkFactory
    session_lifetime: timedelta

    def __call__(
        self, identity: ProviderIdentity, client: Client, previous_token: str | None = None
    ) -> OpenedSession:
        now = utc_now()
        try:
            email = _verified_email(identity)
            with self.open_unit_of_work() as work:
                entry = (
                    _find_linked(work, identity)
                    or _link_existing(work, identity, email, now)
                    or _create_from_invitation(work, identity, email, now)
                )
                # Una cuenta desactivada recibe la misma respuesta que una inexistente.
                if entry is None or not entry.user.is_active:
                    raise ExternalLoginRejectedError(RejectionReason.NOT_INVITED)
                if previous_token is not None:
                    work.sessions.delete_by_token_hash(hash_token(previous_token))
                opened = open_session(work, entry.user, client, self.session_lifetime, now)
                work.commit()
        except ExternalLoginRejectedError:
            record_event(SecurityEvent.EXTERNAL_LOGIN_REJECTED, None)
            raise
        _record_entry(entry)
        return opened


def _record_entry(entry: _Entry) -> None:
    """Se llama tras confirmar la transacción: el registro no debe afirmar lo que no se guardó."""
    user_id = entry.user.id
    if entry.invitation_id is not None:
        record_event(SecurityEvent.INVITATION_USED, user_id, invitation_id=entry.invitation_id)
    if entry.linked:
        record_event(SecurityEvent.EXTERNAL_IDENTITY_LINKED, user_id)
    record_event(SecurityEvent.LOGIN_SUCCEEDED, user_id)


def _verified_email(identity: ProviderIdentity) -> EmailAddress:
    if not identity.email_verified:
        raise ExternalLoginRejectedError(RejectionReason.UNVERIFIED_EMAIL)
    try:
        return EmailAddress(identity.email)
    except InvalidValueError:
        raise ExternalLoginRejectedError(RejectionReason.UNVERIFIED_EMAIL) from None


def _find_linked(work: UnitOfWork, identity: ProviderIdentity) -> _Entry | None:
    linked = work.users.find_external_identity(identity.provider, identity.provider_user_id)
    user = work.users.lock(linked.user_id) if linked else None
    return _Entry(user) if user else None


def _link_existing(
    work: UnitOfWork, identity: ProviderIdentity, email: EmailAddress, now: datetime
) -> _Entry | None:
    found = work.users.find_by_email(email)
    if found is None:
        return None
    user = work.users.lock(found.id)
    # Otra cuenta del proveedor con el mismo correo puede ser de otra persona.
    if (
        user is None
        or not user.is_active
        or work.users.has_external_identity(user.id, identity.provider)
    ):
        raise ExternalLoginRejectedError(RejectionReason.NOT_INVITED)
    _link(work, user, identity, now)
    return _Entry(user, linked=True)


def _create_from_invitation(
    work: UnitOfWork, identity: ProviderIdentity, email: EmailAddress, now: datetime
) -> _Entry | None:
    invitation = work.invitations.lock_open_by_email(email)
    if invitation is None or invitation.status(now) is not InvitationStatus.PENDING:
        return None
    name = (identity.name or "").strip()[:MAX_NAME_LENGTH] or email.value.split("@")[0]
    user = UserAccount(name=name, email=email, role=invitation.role)
    work.users.add(user)
    work.invitations.update(invitation.use(now))
    _link(work, user, identity, now)
    return _Entry(user, linked=True, invitation_id=invitation.id)


def _link(work: UnitOfWork, user: UserAccount, identity: ProviderIdentity, now: datetime) -> None:
    work.users.add_external_identity(
        ExternalIdentity(
            user_id=user.id,
            provider=identity.provider,
            provider_user_id=identity.provider_user_id,
            email_verified=True,
            linked_at=now,
        )
    )
