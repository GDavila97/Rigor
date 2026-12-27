import hmac
from dataclasses import dataclass
from datetime import timedelta

from rigor.application.access.credentials import PasswordPolicy
from rigor.application.access.events import SecurityEvent, record_event
from rigor.application.access.sessions import Client, OpenedSession, open_session
from rigor.domain.accounts import UserAccount, UserRole
from rigor.domain.errors import ConflictError, ForbiddenError, NotFoundError
from rigor.domain.operations import Setting
from rigor.domain.tokens import hash_setup_code, new_setup_code
from rigor.domain.validation import utc_now
from rigor.domain.values import EmailAddress
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory

SETUP_CODE_KEY = "setup_code_hash"


@dataclass(frozen=True, slots=True)
class IssueSetupCode:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self) -> str | None:
        """Reemplaza el código anterior. Devuelve `None` si ya existe un administrador."""
        with self.open_unit_of_work() as work:
            work.users.lock_administrators()
            if work.users.has_administrator():
                return None
            code = new_setup_code()
            work.settings.save(Setting(key=SETUP_CODE_KEY, value=hash_setup_code(code)))
            work.commit()
        return code


@dataclass(frozen=True, slots=True)
class IsSetupPending:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self) -> bool:
        with self.open_unit_of_work() as work:
            return not work.users.has_administrator()


@dataclass(frozen=True, slots=True)
class SetUpAdministrator:
    open_unit_of_work: UnitOfWorkFactory
    passwords: PasswordPolicy
    session_lifetime: timedelta

    def __call__(
        self, *, code: str, name: str, email: str, password: str, client: Client
    ) -> OpenedSession:
        with self.open_unit_of_work() as work:
            work.users.lock_administrators()
            if work.users.has_administrator():
                raise NotFoundError("No se encontró lo solicitado")
            expected = work.settings.get(SETUP_CODE_KEY)
            if expected is None or not hmac.compare_digest(
                str(expected.value), hash_setup_code(code)
            ):
                record_event(SecurityEvent.SETUP_CODE_REJECTED, None)
                raise ForbiddenError("El código de configuración no es válido")
            user = _add_administrator(work, self.passwords, name, email, password)
            opened = open_session(work, user, client, self.session_lifetime, utc_now())
            work.commit()
        record_event(SecurityEvent.ADMINISTRATOR_CREATED, user.id)
        return opened


@dataclass(frozen=True, slots=True)
class CreateAdministratorFromConsole:
    open_unit_of_work: UnitOfWorkFactory
    passwords: PasswordPolicy

    def __call__(self, *, name: str, email: str, password: str) -> UserAccount:
        with self.open_unit_of_work() as work:
            work.users.lock_administrators()
            if work.users.has_administrator():
                raise ConflictError("Ya existe un administrador")
            user = _add_administrator(work, self.passwords, name, email, password)
            work.commit()
        record_event(SecurityEvent.ADMINISTRATOR_CREATED, user.id)
        return user


def _add_administrator(
    work: UnitOfWork, passwords: PasswordPolicy, name: str, email: str, password: str
) -> UserAccount:
    address = EmailAddress(email)
    user = UserAccount(
        name=name,
        email=address,
        password_hash=passwords.hash(password, address),
        role=UserRole.ADMIN,
    )
    work.users.add(user)
    work.settings.delete(SETUP_CODE_KEY)
    return user
