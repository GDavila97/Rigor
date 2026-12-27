from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID

from rigor.application.access.credentials import CredentialCheck, PasswordPolicy
from rigor.application.access.events import SecurityEvent, record_event
from rigor.application.access.links import IssuedLink, LinkDelivery
from rigor.application.access.sessions import Access
from rigor.domain.accounts import PasswordReset, UserAccount
from rigor.domain.errors import ConflictError, InvalidValueError, NotFoundError
from rigor.domain.tokens import hash_token, new_token
from rigor.domain.validation import utc_now
from rigor.domain.values import EmailAddress
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory

USER_NOT_FOUND = "No existe el usuario"
INVALID_LINK = "El enlace no es válido o ya venció"


@dataclass(frozen=True, slots=True)
class PasswordReplacement:
    """Todo cambio de contraseña cierra sesiones, anula enlaces y olvida los intentos."""

    policy: PasswordPolicy
    credentials: CredentialCheck

    def apply(
        self,
        work: UnitOfWork,
        user: UserAccount,
        password: str,
        *,
        keep_session: UUID | None = None,
    ) -> None:
        password_hash = self.policy.hash(password, user.email)
        work.users.update(replace(user, password_hash=password_hash))
        work.sessions.delete_by_user(user.id, keep=keep_session)
        work.password_resets.delete_by_user(user.id)
        self.credentials.forget_attempts(work, user.email)


@dataclass(frozen=True, slots=True)
class ChangePassword:
    open_unit_of_work: UnitOfWorkFactory
    replacement: PasswordReplacement

    def __call__(self, access: Access, *, current_password: str, password: str) -> None:
        if access.user.password_hash is None:
            raise ConflictError(
                "La cuenta no tiene contraseña: un administrador puede generar un enlace"
            )
        self.replacement.policy.require_strong(password, access.user.email)
        checked = self.replacement.credentials.check(access.user.email.value, current_password)
        with self.open_unit_of_work() as work:
            user = work.users.lock(checked.id)
            if user is None or user.password_hash != checked.password_hash:
                raise ConflictError("La contraseña cambió mientras tanto")
            self.replacement.apply(work, user, password, keep_session=access.session.id)
            work.commit()
        record_event(SecurityEvent.PASSWORD_CHANGED, user.id)


@dataclass(frozen=True, slots=True)
class CreatePasswordReset:
    open_unit_of_work: UnitOfWorkFactory
    links: LinkDelivery
    lifetime: timedelta

    def __call__(self, user_id: UUID, *, actor_id: UUID) -> IssuedLink:
        token = new_token()
        reset = PasswordReset(
            user_id=user_id, token_hash=hash_token(token), expires_at=utc_now() + self.lifetime
        )
        with self.open_unit_of_work() as work:
            user = work.users.lock(user_id)
            if user is None:
                raise NotFoundError(USER_NOT_FOUND)
            if not user.is_active:
                raise ConflictError("La cuenta está desactivada")
            work.password_resets.replace(reset)
            work.commit()
        record_event(SecurityEvent.PASSWORD_RESET_CREATED, user_id, actor_id=actor_id)
        return self.links.password_reset(user.email, token, reset.expires_at)


@dataclass(frozen=True, slots=True)
class ResetPassword:
    open_unit_of_work: UnitOfWorkFactory
    replacement: PasswordReplacement

    def __call__(self, *, token: str, password: str) -> None:
        with self.open_unit_of_work() as work:
            reset = work.password_resets.find_by_token_hash(hash_token(token))
            if reset is None or not reset.is_valid(utc_now()):
                raise NotFoundError(INVALID_LINK)
            user = work.users.lock(reset.user_id)
            if user is None or not user.is_active or not work.password_resets.consume(reset.id):
                raise NotFoundError(INVALID_LINK)
            self.replacement.apply(work, user, password)
            work.commit()
        record_event(SecurityEvent.PASSWORD_RESET_USED, user.id)


@dataclass(frozen=True, slots=True)
class ResetPasswordFromConsole:
    open_unit_of_work: UnitOfWorkFactory
    replacement: PasswordReplacement

    def __call__(self, *, email: str, password: str) -> None:
        with self.open_unit_of_work() as work:
            found = work.users.find_by_email(EmailAddress(email))
            user = work.users.lock(found.id) if found else None
            if user is None:
                raise InvalidValueError("email", "no corresponde a ninguna cuenta")
            self.replacement.apply(work, user, password)
            work.commit()
        record_event(SecurityEvent.PASSWORD_CHANGED, user.id)
