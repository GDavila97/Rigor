from dataclasses import dataclass, replace
from uuid import UUID

from rigor.application.access.events import SecurityEvent, record_event
from rigor.domain.accounts import UserAccount, UserRole
from rigor.domain.errors import ConflictError, NotFoundError
from rigor.domain.validation import utc_now
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory


@dataclass(frozen=True, slots=True)
class ListUsers:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self) -> list[UserAccount]:
        with self.open_unit_of_work() as work:
            return work.users.list_all()


@dataclass(frozen=True, slots=True)
class ChangeRole:
    """Se aplica en la siguiente petición: el rol se lee de la cuenta, no de la sesión."""

    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, user_id: UUID, role: UserRole, *, actor_id: UUID) -> UserAccount:
        with self.open_unit_of_work() as work:
            user = _lock_user(work, user_id)
            if user.role is role:
                return user
            if role is not UserRole.ADMIN:
                _require_another_administrator(work, user)
            changed = replace(user, role=role)
            work.users.update(changed)
            work.commit()
        record_event(SecurityEvent.ROLE_CHANGED, user_id, actor_id=actor_id)
        return changed


@dataclass(frozen=True, slots=True)
class DisableUser:
    """Cierra sus sesiones y anula sus enlaces. Conserva sus proyectos."""

    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, user_id: UUID, *, actor_id: UUID) -> UserAccount:
        if user_id == actor_id:
            raise ConflictError("Un administrador no puede desactivar su propia cuenta")
        with self.open_unit_of_work() as work:
            user = _lock_user(work, user_id)
            if not user.is_active:
                return user
            _require_another_administrator(work, user)
            disabled = replace(user, disabled_at=utc_now())
            work.users.update(disabled)
            work.sessions.delete_by_user(user_id)
            work.password_resets.delete_by_user(user_id)
            work.commit()
        record_event(SecurityEvent.USER_DISABLED, user_id, actor_id=actor_id)
        return disabled


@dataclass(frozen=True, slots=True)
class EnableUser:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, user_id: UUID, *, actor_id: UUID) -> UserAccount:
        with self.open_unit_of_work() as work:
            user = _lock_user(work, user_id)
            if user.is_active:
                return user
            enabled = replace(user, disabled_at=None)
            work.users.update(enabled)
            work.commit()
        record_event(SecurityEvent.USER_ENABLED, user_id, actor_id=actor_id)
        return enabled


def _lock_user(work: UnitOfWork, user_id: UUID) -> UserAccount:
    # Primero el conjunto: dos administradores no pueden retirarse el uno al otro a la vez.
    work.users.lock_administrators()
    user = work.users.lock(user_id)
    if user is None:
        raise NotFoundError("No existe el usuario")
    return user


def _require_another_administrator(work: UnitOfWork, user: UserAccount) -> None:
    if user.is_active_admin and work.users.count_active_administrators() == 1:
        raise ConflictError("Debe quedar al menos un administrador activo")
