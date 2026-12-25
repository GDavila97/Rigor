from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from rigor.adapters.postgres.tables.accounts import (
    ExternalIdentityRow,
    InvitationRow,
    SessionRow,
    UserAccountRow,
)
from rigor.domain.accounts import (
    ExternalIdentity,
    ExternalProvider,
    Invitation,
    Session,
    UserAccount,
)
from rigor.domain.values import EmailAddress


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
            )
        )
        self._session.flush()

    def find_by_token_hash(self, token_hash: str) -> Invitation | None:
        row = self._session.scalar(
            select(InvitationRow).where(InvitationRow.token_hash == token_hash)
        )
        if row is None:
            return None
        return Invitation(
            id=row.id,
            email=EmailAddress(row.email),
            role=row.role,
            token_hash=row.token_hash,
            created_by=row.created_by,
            expires_at=row.expires_at,
            used_at=row.used_at,
        )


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
            )
        )
        self._session.flush()

    def find_by_token_hash(self, token_hash: str) -> Session | None:
        row = self._session.scalar(select(SessionRow).where(SessionRow.token_hash == token_hash))
        if row is None:
            return None
        return Session(
            id=row.id,
            user_id=row.user_id,
            token_hash=row.token_hash,
            expires_at=row.expires_at,
            ip=row.ip,
            user_agent=row.user_agent,
            created_at=row.created_at,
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
    )
