from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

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
                user = (
                    _find_linked(work, identity)
                    or _link_existing(work, identity, email, now)
                    or _create_from_invitation(work, identity, email, now)
                )
                # Una cuenta desactivada recibe la misma respuesta que una inexistente.
                if user is None or not user.is_active:
                    raise ExternalLoginRejectedError(RejectionReason.NOT_INVITED)
                if previous_token is not None:
                    work.sessions.delete_by_token_hash(hash_token(previous_token))
                opened = open_session(work, user, client, self.session_lifetime, now)
                work.commit()
        except ExternalLoginRejectedError:
            record_event(SecurityEvent.EXTERNAL_LOGIN_REJECTED, None)
            raise
        record_event(SecurityEvent.LOGIN_SUCCEEDED, opened.user.id)
        return opened


def _verified_email(identity: ProviderIdentity) -> EmailAddress:
    if not identity.email_verified:
        raise ExternalLoginRejectedError(RejectionReason.UNVERIFIED_EMAIL)
    try:
        return EmailAddress(identity.email)
    except InvalidValueError:
        raise ExternalLoginRejectedError(RejectionReason.UNVERIFIED_EMAIL) from None


def _find_linked(work: UnitOfWork, identity: ProviderIdentity) -> UserAccount | None:
    linked = work.users.find_external_identity(identity.provider, identity.provider_user_id)
    return work.users.lock(linked.user_id) if linked else None


def _link_existing(
    work: UnitOfWork, identity: ProviderIdentity, email: EmailAddress, now: datetime
) -> UserAccount | None:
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
    return user


def _create_from_invitation(
    work: UnitOfWork, identity: ProviderIdentity, email: EmailAddress, now: datetime
) -> UserAccount | None:
    invitation = work.invitations.lock_open_by_email(email)
    if invitation is None or invitation.status(now) is not InvitationStatus.PENDING:
        return None
    name = (identity.name or "").strip()[:MAX_NAME_LENGTH] or email.value.split("@")[0]
    user = UserAccount(name=name, email=email, role=invitation.role)
    work.users.add(user)
    work.invitations.update(invitation.use(now))
    _link(work, user, identity, now)
    record_event(SecurityEvent.INVITATION_USED, user.id, invitation_id=invitation.id)
    return user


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
    record_event(SecurityEvent.EXTERNAL_IDENTITY_LINKED, user.id)
