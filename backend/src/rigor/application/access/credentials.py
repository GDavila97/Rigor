import math
from collections.abc import Callable
from dataclasses import dataclass

from rigor.application.access.events import SecurityEvent, record_event
from rigor.domain.accounts import UserAccount
from rigor.domain.errors import InvalidCredentialsError, TooManyAttemptsError
from rigor.domain.passwords import MAX_PASSWORD_LENGTH, require_strong_password
from rigor.domain.throttling import FORGET_AFTER
from rigor.domain.validation import utc_now
from rigor.domain.values import EmailAddress
from rigor.ports.security import CommonPasswords, PasswordHasher
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory


@dataclass(frozen=True, slots=True)
class PasswordPolicy:
    hasher: PasswordHasher
    common_passwords: CommonPasswords

    def hash(self, password: str, email: EmailAddress) -> str:
        self.require_strong(password, email)
        return self.hasher.hash(password)

    def require_strong(self, password: str, email: EmailAddress) -> None:
        require_strong_password(password, email, self.common_passwords.__contains__)


@dataclass(frozen=True, slots=True)
class CredentialCheck:
    """Comprueba correo y contraseña sin revelar si la cuenta existe."""

    open_unit_of_work: UnitOfWorkFactory
    hasher: PasswordHasher
    # Los contadores se guardan con una clave derivada: la base no acumula correos ajenos.
    throttle_key: Callable[[EmailAddress], str]

    def check(self, email: str, password: str) -> UserAccount:
        address = EmailAddress(email)
        now = utc_now()
        # El intento se cuenta antes de verificarlo: varias peticiones a la vez no lo eluden.
        with self.open_unit_of_work() as work:
            throttle = work.login_throttles.lock(self.throttle_key(address), now)
            if throttle.locked_until is not None and throttle.is_locked(now):
                raise TooManyAttemptsError(math.ceil((throttle.locked_until - now).total_seconds()))
            throttle = throttle.count_attempt(now)
            work.login_throttles.update(throttle)
            work.login_throttles.delete_older_than(now - FORGET_AFTER)
            user = work.users.find_by_email(address)
            work.commit()

        correct = self.hasher.verify(
            password[: MAX_PASSWORD_LENGTH + 1], user.password_hash if user else None
        )
        if user is None or not correct or not user.is_active:
            user_id = user.id if user else None
            record_event(SecurityEvent.LOGIN_FAILED, user_id)
            if throttle.is_locked(now):
                record_event(SecurityEvent.ACCOUNT_LOCKED, user_id)
            raise InvalidCredentialsError
        return user

    def rehash(self, password: str, user: UserAccount) -> str | None:
        """Actualiza los hashes creados con parámetros anteriores."""
        if user.password_hash is None or not self.hasher.needs_rehash(user.password_hash):
            return None
        return self.hasher.hash(password)

    def forget_attempts(self, work: UnitOfWork, email: EmailAddress) -> None:
        work.login_throttles.delete(self.throttle_key(email))
