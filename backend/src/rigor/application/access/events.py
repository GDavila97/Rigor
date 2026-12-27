from enum import StrEnum
from uuid import UUID

import structlog

from rigor.logs import SECURITY_LOGGER

logger = structlog.get_logger(SECURITY_LOGGER)


class SecurityEvent(StrEnum):
    SETUP_CODE_REJECTED = "setup_code_rejected"
    ADMINISTRATOR_CREATED = "administrator_created"
    LOGIN_SUCCEEDED = "login_succeeded"
    LOGIN_FAILED = "login_failed"
    ACCOUNT_LOCKED = "account_locked"
    LOGGED_OUT = "logged_out"
    SESSIONS_CLOSED = "sessions_closed"
    PASSWORD_CHANGED = "password_changed"  # noqa: S105
    PASSWORD_RESET_CREATED = "password_reset_created"  # noqa: S105
    PASSWORD_RESET_USED = "password_reset_used"  # noqa: S105
    INVITATION_CREATED = "invitation_created"
    INVITATION_REGENERATED = "invitation_regenerated"
    INVITATION_REVOKED = "invitation_revoked"
    INVITATION_USED = "invitation_used"
    EXTERNAL_IDENTITY_LINKED = "external_identity_linked"
    EXTERNAL_LOGIN_REJECTED = "external_login_rejected"
    ROLE_CHANGED = "role_changed"
    USER_DISABLED = "user_disabled"
    USER_ENABLED = "user_enabled"


def record_event(event: SecurityEvent, user_id: UUID | None, **related_ids: UUID) -> None:
    """Solo admite identificadores: así un correo o un token no pueden llegar al registro."""
    logger.info(
        "Evento de seguridad",
        type=event.value,
        user_id=str(user_id) if user_id else None,
        **{name: str(value) for name, value in related_ids.items()},
    )
