from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import Select, delete, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session as OrmSession

from rigor.adapters.postgres.tables.accounts import (
    ExternalIdentityRow,
    InvitationRow,
    LoginThrottleRow,
    PasswordResetRow,
    SessionRow,
    UserAccountRow,
)
from rigor.domain.accounts import (
    ExternalIdentity,
    ExternalProvider,
    Invitation,
    PasswordReset,
    Session,
    UserAccount,
    UserRole,
)
from rigor.domain.throttling import LoginThrottle
from rigor.domain.values import EmailAddress

# Identifica el bloqueo dentro de la base; cualquier número fijo sirve.
ADMINISTRATORS_LOCK = 7_246_001


class PostgresUserRepository:
    def __init__(self, session: OrmSession) -> None:
        self._session = session

    def add(self, user: UserAccount) -> None:
        self._session.add(
            UserAccountRow(
                id=user.id,
                name=user.name,
                email=user.email.value,
                password_hash=user.password_hash,
                role=user.role,
                created_at=user.created_at,
                last_access_at=user.last_access_at,
                disabled_at=user.disabled_at,
            )
        )
        self._session.flush()

    def get(self, user_id: UUID) -> UserAccount | None:
        row = self._session.get(UserAccountRow, user_id)
        return _to_user(row) if row else None

    def find_by_email(self, email: EmailAddress) -> UserAccount | None:
        row = self._session.scalar(
            select(UserAccountRow).where(UserAccountRow.email == email.value)
        )
        return _to_user(row) if row else None

    def list_all(self) -> list[UserAccount]:
        rows = self._session.scalars(
            select(UserAccountRow).order_by(UserAccountRow.created_at, UserAccountRow.id)
        )
        return [_to_user(row) for row in rows]

    def lock(self, user_id: UUID) -> UserAccount | None:
        row = self._session.get(
            UserAccountRow, user_id, with_for_update=True, populate_existing=True
        )
        return _to_user(row) if row else None

    def update(self, user: UserAccount) -> None:
        self._session.execute(
            update(UserAccountRow)
            .where(UserAccountRow.id == user.id)
            .values(
                name=user.name,
                password_hash=user.password_hash,
                role=user.role,
                last_access_at=user.last_access_at,
                disabled_at=user.disabled_at,
            )
        )

    def lock_administrators(self) -> None:
        self._session.execute(select(func.pg_advisory_xact_lock(ADMINISTRATORS_LOCK)))

    def has_administrator(self) -> bool:
        administrator = exists().where(UserAccountRow.role == UserRole.ADMIN)
        return bool(self._session.scalar(select(administrator)))

    def count_active_administrators(self) -> int:
        count = self._session.scalar(
            select(func.count())
            .select_from(UserAccountRow)
            .where(UserAccountRow.role == UserRole.ADMIN, UserAccountRow.disabled_at.is_(None))
        )
        return count or 0

    def add_external_identity(self, identity: ExternalIdentity) -> None:
        self._session.add(
            ExternalIdentityRow(
                id=identity.id,
                user_id=identity.user_id,
                provider=identity.provider,
                provider_user_id=identity.provider_user_id,
                email_verified=identity.email_verified,
                linked_at=identity.linked_at,
            )
        )
        self._session.flush()

    def find_external_identity(
        self, provider: ExternalProvider, provider_user_id: str
    ) -> ExternalIdentity | None:
        row = self._session.scalar(
            select(ExternalIdentityRow).where(
                ExternalIdentityRow.provider == provider,
                ExternalIdentityRow.provider_user_id == provider_user_id,
            )
        )
        if row is None:
            return None
        return ExternalIdentity(
            id=row.id,
            user_id=row.user_id,
            provider=row.provider,
            provider_user_id=row.provider_user_id,
            email_verified=row.email_verified,
            linked_at=row.linked_at,
        )

    def has_external_identity(self, user_id: UUID, provider: ExternalProvider) -> bool:
        identity = exists().where(
            ExternalIdentityRow.user_id == user_id, ExternalIdentityRow.provider == provider
        )
        return bool(self._session.scalar(select(identity)))


class PostgresInvitationRepository:
    def __init__(self, session: OrmSession) -> None:
        self._session = session

    def add(self, invitation: Invitation) -> None:
        self._session.add(
            InvitationRow(
                id=invitation.id,
                email=invitation.email.value,
                role=invitation.role,
                token_hash=invitation.token_hash,
                created_by=invitation.created_by,
                expires_at=invitation.expires_at,
                used_at=invitation.used_at,
                revoked_at=invitation.revoked_at,
            )
        )
        self._session.flush()

    def find_by_token_hash(self, token_hash: str) -> Invitation | None:
        row = self._session.scalar(
            select(InvitationRow).where(InvitationRow.token_hash == token_hash)
        )
        return _to_invitation(row) if row else None

    def lock(self, invitation_id: UUID) -> Invitation | None:
        return self._lock(select(InvitationRow).where(InvitationRow.id == invitation_id))

    def lock_by_token_hash(self, token_hash: str) -> Invitation | None:
        return self._lock(select(InvitationRow).where(InvitationRow.token_hash == token_hash))

    def lock_open_by_email(self, email: EmailAddress) -> Invitation | None:
        return self._lock(
            select(InvitationRow).where(
                InvitationRow.email == email.value,
                InvitationRow.used_at.is_(None),
                InvitationRow.revoked_at.is_(None),
            )
        )

    def list_all(self) -> list[Invitation]:
        rows = self._session.scalars(
            select(InvitationRow).order_by(InvitationRow.expires_at.desc(), InvitationRow.id)
        )
        return [_to_invitation(row) for row in rows]

    def update(self, invitation: Invitation) -> None:
        self._session.execute(
            update(InvitationRow)
            .where(InvitationRow.id == invitation.id)
            .values(
                token_hash=invitation.token_hash,
                expires_at=invitation.expires_at,
                used_at=invitation.used_at,
                revoked_at=invitation.revoked_at,
            )
        )
        self._session.flush()

    def _lock(self, query: Select[InvitationRow]) -> Invitation | None:
        row = self._session.scalar(
            query.with_for_update(), execution_options={"populate_existing": True}
        )
        return _to_invitation(row) if row else None


class PostgresSessionRepository:
    def __init__(self, session: OrmSession) -> None:
        self._session = session

    def add(self, session: Session) -> None:
        self._session.add(
            SessionRow(
                id=session.id,
                user_id=session.user_id,
                token_hash=session.token_hash,
                expires_at=session.expires_at,
                ip=session.ip,
                user_agent=session.user_agent,
                created_at=session.created_at,
                last_seen_at=session.last_seen_at,
            )
        )
        self._session.flush()

    def find_by_token_hash(self, token_hash: str) -> Session | None:
        row = self._session.scalar(select(SessionRow).where(SessionRow.token_hash == token_hash))
        return _to_session(row) if row else None

    def list_by_user(self, user_id: UUID) -> list[Session]:
        rows = self._session.scalars(
            select(SessionRow)
            .where(SessionRow.user_id == user_id)
            .order_by(SessionRow.last_seen_at.desc(), SessionRow.id)
        )
        return [_to_session(row) for row in rows]

    def touch(self, session_id: UUID, now: datetime) -> None:
        self._session.execute(
            update(SessionRow).where(SessionRow.id == session_id).values(last_seen_at=now)
        )

    def delete_by_token_hash(self, token_hash: str) -> None:
        self._session.execute(delete(SessionRow).where(SessionRow.token_hash == token_hash))

    def delete_owned(self, session_id: UUID, user_id: UUID) -> bool:
        deleted = self._session.scalar(
            delete(SessionRow)
            .where(SessionRow.id == session_id, SessionRow.user_id == user_id)
            .returning(SessionRow.id)
        )
        return deleted is not None

    def delete_by_user(self, user_id: UUID, *, keep: UUID | None = None) -> int:
        query = delete(SessionRow).where(SessionRow.user_id == user_id)
        if keep is not None:
            query = query.where(SessionRow.id != keep)
        return len(self._session.scalars(query.returning(SessionRow.id)).all())

    def delete_expired(self, now: datetime, idle_limit: timedelta) -> None:
        self._session.execute(
            delete(SessionRow).where(
                or_(SessionRow.expires_at <= now, SessionRow.last_seen_at <= now - idle_limit)
            )
        )


class PostgresPasswordResetRepository:
    def __init__(self, session: OrmSession) -> None:
        self._session = session

    def replace(self, reset: PasswordReset) -> None:
        values = {"id": reset.id, "token_hash": reset.token_hash, "expires_at": reset.expires_at}
        self._session.execute(
            insert(PasswordResetRow)
            .values(user_id=reset.user_id, **values)
            .on_conflict_do_update(index_elements=[PasswordResetRow.user_id], set_=values)
        )

    def find_by_token_hash(self, token_hash: str) -> PasswordReset | None:
        row = self._session.scalar(
            select(PasswordResetRow).where(PasswordResetRow.token_hash == token_hash)
        )
        if row is None:
            return None
        return PasswordReset(
            id=row.id, user_id=row.user_id, token_hash=row.token_hash, expires_at=row.expires_at
        )

    def consume(self, reset_id: UUID) -> bool:
        deleted = self._session.scalar(
            delete(PasswordResetRow)
            .where(PasswordResetRow.id == reset_id)
            .returning(PasswordResetRow.id)
        )
        return deleted is not None

    def delete_by_user(self, user_id: UUID) -> None:
        self._session.execute(delete(PasswordResetRow).where(PasswordResetRow.user_id == user_id))


class PostgresLoginThrottleRepository:
    def __init__(self, session: OrmSession) -> None:
        self._session = session

    def lock(self, key_hash: str, now: datetime) -> LoginThrottle:
        self._session.execute(
            insert(LoginThrottleRow)
            .values(key_hash=key_hash, failed_attempts=0, last_attempt_at=now)
            .on_conflict_do_nothing()
        )
        row = self._session.scalars(
            select(LoginThrottleRow).where(LoginThrottleRow.key_hash == key_hash).with_for_update()
        ).one()
        return LoginThrottle(
            key_hash=row.key_hash,
            failed_attempts=row.failed_attempts,
            last_attempt_at=row.last_attempt_at,
            locked_until=row.locked_until,
        )

    def update(self, throttle: LoginThrottle) -> None:
        self._session.execute(
            update(LoginThrottleRow)
            .where(LoginThrottleRow.key_hash == throttle.key_hash)
            .values(
                failed_attempts=throttle.failed_attempts,
                last_attempt_at=throttle.last_attempt_at,
                locked_until=throttle.locked_until,
            )
        )

    def delete(self, key_hash: str) -> None:
        self._session.execute(delete(LoginThrottleRow).where(LoginThrottleRow.key_hash == key_hash))

    def delete_older_than(self, limit: datetime) -> None:
        self._session.execute(
            delete(LoginThrottleRow).where(LoginThrottleRow.last_attempt_at < limit)
        )


def _to_user(row: UserAccountRow) -> UserAccount:
    return UserAccount(
        id=row.id,
        name=row.name,
        email=EmailAddress(row.email),
        password_hash=row.password_hash,
        role=row.role,
        created_at=row.created_at,
        last_access_at=row.last_access_at,
        disabled_at=row.disabled_at,
    )


def _to_invitation(row: InvitationRow) -> Invitation:
    return Invitation(
        id=row.id,
        email=EmailAddress(row.email),
        role=row.role,
        token_hash=row.token_hash,
        created_by=row.created_by,
        expires_at=row.expires_at,
        used_at=row.used_at,
        revoked_at=row.revoked_at,
    )


def _to_session(row: SessionRow) -> Session:
    return Session(
        id=row.id,
        user_id=row.user_id,
        token_hash=row.token_hash,
        expires_at=row.expires_at,
        ip=row.ip,
        user_agent=row.user_agent,
        created_at=row.created_at,
        last_seen_at=row.last_seen_at,
    )
