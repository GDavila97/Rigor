from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from ipaddress import IPv4Address, IPv6Address
from uuid import UUID

from rigor.application.access.credentials import CredentialCheck
from rigor.application.access.events import SecurityEvent, record_event
from rigor.domain.accounts import MAX_USER_AGENT_LENGTH, Session, UserAccount
from rigor.domain.errors import InvalidCredentialsError, NotFoundError
from rigor.domain.tokens import hash_token, new_token
from rigor.domain.validation import utc_now
from rigor.ports.unit_of_work import UnitOfWork, UnitOfWorkFactory


@dataclass(frozen=True, slots=True)
class Client:
    ip: IPv4Address | IPv6Address | None = None
    user_agent: str | None = None


@dataclass(frozen=True, slots=True)
class Access:
    user: UserAccount
    session: Session


@dataclass(frozen=True, slots=True)
class OpenedSession:
    user: UserAccount
    session: Session
    token: str = field(repr=False)


def open_session(
    work: UnitOfWork, user: UserAccount, client: Client, lifetime: timedelta, now: datetime
) -> OpenedSession:
    """La cuenta debe estar bloqueada o recién creada en esta transacción."""
    token = new_token()
    session = Session(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=now + lifetime,
        ip=client.ip,
        user_agent=_clean_user_agent(client.user_agent),
        created_at=now,
        last_seen_at=now,
    )
    user = replace(user, last_access_at=now)
    work.users.update(user)
    work.sessions.add(session)
    return OpenedSession(user, session, token)


def _clean_user_agent(user_agent: str | None) -> str | None:
    return user_agent.replace("\0", "")[:MAX_USER_AGENT_LENGTH] if user_agent else None


@dataclass(frozen=True, slots=True)
class LogIn:
    open_unit_of_work: UnitOfWorkFactory
    credentials: CredentialCheck
    idle_limit: timedelta
    lifetime: timedelta

    def __call__(
        self, *, email: str, password: str, client: Client, previous_token: str | None = None
    ) -> OpenedSession:
        checked = self.credentials.check(email, password)
        now = utc_now()
        with self.open_unit_of_work() as work:
            user = work.users.lock(checked.id)
            # La cuenta pudo cambiar mientras se comprobaba la contraseña.
            if user is None or not user.is_active or user.password_hash != checked.password_hash:
                raise InvalidCredentialsError
            if new_hash := self.credentials.rehash(password, user):
                user = replace(user, password_hash=new_hash)
            self.credentials.forget_attempts(work, user.email)
            if previous_token is not None:
                work.sessions.delete_by_token_hash(hash_token(previous_token))
            work.sessions.delete_expired(now, self.idle_limit)
            opened = open_session(work, user, client, self.lifetime, now)
            work.commit()
        record_event(SecurityEvent.LOGIN_SUCCEEDED, user.id)
        return opened


@dataclass(frozen=True, slots=True)
class Authenticate:
    open_unit_of_work: UnitOfWorkFactory
    idle_limit: timedelta

    def __call__(self, token: str) -> Access | None:
        now = utc_now()
        with self.open_unit_of_work() as work:
            session = work.sessions.find_by_token_hash(hash_token(token))
            if session is None:
                return None
            user = work.users.get(session.user_id)
            if user is None or not user.is_active or not session.is_valid(now, self.idle_limit):
                work.sessions.delete_by_token_hash(session.token_hash)
                work.commit()
                return None
            if session.needs_touch(now):
                work.sessions.touch(session.id, now)
                work.commit()
                session = replace(session, last_seen_at=now)
        return Access(user, session)


@dataclass(frozen=True, slots=True)
class LogOut:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, access: Access) -> None:
        with self.open_unit_of_work() as work:
            work.sessions.delete_by_token_hash(access.session.token_hash)
            work.commit()
        record_event(SecurityEvent.LOGGED_OUT, access.user.id)


@dataclass(frozen=True, slots=True)
class ListSessions:
    open_unit_of_work: UnitOfWorkFactory
    idle_limit: timedelta

    def __call__(self, user_id: UUID) -> list[Session]:
        now = utc_now()
        with self.open_unit_of_work() as work:
            sessions = work.sessions.list_by_user(user_id)
        return [session for session in sessions if session.is_valid(now, self.idle_limit)]


@dataclass(frozen=True, slots=True)
class CloseSession:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, session_id: UUID, *, user_id: UUID) -> None:
        with self.open_unit_of_work() as work:
            if not work.sessions.delete_owned(session_id, user_id):
                raise NotFoundError("No existe la sesión")
            work.commit()
        record_event(SecurityEvent.SESSIONS_CLOSED, user_id)


@dataclass(frozen=True, slots=True)
class CloseOtherSessions:
    open_unit_of_work: UnitOfWorkFactory

    def __call__(self, access: Access) -> None:
        with self.open_unit_of_work() as work:
            work.sessions.delete_by_user(access.user.id, keep=access.session.id)
            work.commit()
        record_event(SecurityEvent.SESSIONS_CLOSED, access.user.id)
