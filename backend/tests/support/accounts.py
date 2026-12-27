from dataclasses import dataclass, replace
from datetime import datetime
from functools import cache
from uuid import UUID

import psycopg

from rigor.adapters.security.passwords import Argon2PasswordHasher
from rigor.bootstrap import Container
from rigor.domain.accounts import Session, UserAccount, UserRole
from support.api import PASSWORD
from support.database import APP_ROLE, TestDatabase
from support.factories import make_user


@cache
def password_hash() -> str:
    return Argon2PasswordHasher().hash(PASSWORD)


@dataclass(frozen=True, slots=True)
class Accounts:
    container: Container

    def create(
        self, email: str, role: UserRole = UserRole.MEMBER, *, with_password: bool = True
    ) -> UserAccount:
        user = replace(
            make_user(email, role), password_hash=password_hash() if with_password else None
        )
        with self.container.open_unit_of_work() as work:
            work.users.add(user)
            work.commit()
        return user

    def get(self, user_id: UUID) -> UserAccount:
        with self.container.open_unit_of_work() as work:
            user = work.users.get(user_id)
        assert user is not None
        return user

    def list_all(self) -> list[UserAccount]:
        with self.container.open_unit_of_work() as work:
            return work.users.list_all()

    def sessions(self, user_id: UUID) -> list[Session]:
        with self.container.open_unit_of_work() as work:
            return work.sessions.list_by_user(user_id)


def set_time(database: TestDatabase, table: str, column: str, value: datetime) -> None:
    """Mueve una fecha de toda la tabla: evita esperar a que algo venza."""
    with database.connect(APP_ROLE) as connection:
        connection.execute(
            psycopg.sql.SQL("UPDATE {} SET {} = %s").format(
                psycopg.sql.Identifier(table), psycopg.sql.Identifier(column)
            ),
            (value,),
        )
