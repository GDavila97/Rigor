from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Self

FREE_ATTEMPTS = 5
FIRST_LOCK = timedelta(minutes=1)
MAX_LOCK = timedelta(minutes=15)
MAX_DOUBLINGS = 10
FORGET_AFTER = timedelta(hours=24)


@dataclass(frozen=True, slots=True, kw_only=True)
class LoginThrottle:
    """Intentos fallidos de un correo, exista o no su cuenta."""

    key_hash: str
    failed_attempts: int = 0
    last_attempt_at: datetime
    locked_until: datetime | None = None

    def is_locked(self, now: datetime) -> bool:
        return self.locked_until is not None and now < self.locked_until

    def count_attempt(self, now: datetime) -> Self:
        expired = now - self.last_attempt_at >= FORGET_AFTER
        attempts = 1 if expired else self.failed_attempts + 1
        return replace(
            self,
            failed_attempts=attempts,
            last_attempt_at=now,
            locked_until=now + _lock_duration(attempts) if attempts >= FREE_ATTEMPTS else None,
        )


def _lock_duration(attempts: int) -> timedelta:
    doublings = min(attempts - FREE_ATTEMPTS, MAX_DOUBLINGS)
    return min(FIRST_LOCK * 2**doublings, MAX_LOCK)
