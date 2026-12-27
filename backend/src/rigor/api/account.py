"""Rutas de la propia cuenta: sesión actual, sesiones activas y contraseña."""

from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, SecretStr

from rigor.api.cookies import SESSION_COOKIE, delete_cookie
from rigor.api.dependencies import Context, CurrentAccess
from rigor.api.schemas import CurrentSessionOutput, InputModel, UserOutput
from rigor.application.access.passwords import ChangePassword
from rigor.application.access.sessions import (
    CloseOtherSessions,
    CloseSession,
    ListSessions,
    LogOut,
)

router = APIRouter(prefix="/auth", tags=["account"])


class SessionOutput(BaseModel):
    id: UUID
    current: bool
    ip: str | None
    user_agent: str | None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime


class ChangePasswordInput(InputModel):
    current_password: SecretStr
    password: SecretStr


@router.get("/session")
def read_current_session(
    request: Request, access: CurrentAccess, context: Context
) -> CurrentSessionOutput:
    return CurrentSessionOutput(
        user=UserOutput.of(access.user),
        csrf_token=context.csrf.digest(f"session:{request.cookies[SESSION_COOKIE]}"),
    )


@router.post("/logout", status_code=HTTPStatus.NO_CONTENT)
def log_out(response: Response, access: CurrentAccess, context: Context) -> None:
    LogOut(context.container.open_unit_of_work)(access)
    delete_cookie(response, SESSION_COOKIE)


@router.get("/sessions")
def list_sessions(access: CurrentAccess, context: Context) -> list[SessionOutput]:
    sessions = ListSessions(
        context.container.open_unit_of_work, context.settings.session_idle_limit
    )(access.user.id)
    return [
        SessionOutput(
            id=session.id,
            current=session.id == access.session.id,
            ip=str(session.ip) if session.ip else None,
            user_agent=session.user_agent,
            created_at=session.created_at,
            last_seen_at=session.last_seen_at,
            expires_at=session.expires_at,
        )
        for session in sessions
    ]


@router.delete("/sessions", status_code=HTTPStatus.NO_CONTENT)
def close_other_sessions(access: CurrentAccess, context: Context) -> None:
    CloseOtherSessions(context.container.open_unit_of_work)(access)


@router.delete("/sessions/{session_id}", status_code=HTTPStatus.NO_CONTENT)
def close_session(session_id: UUID, access: CurrentAccess, context: Context) -> None:
    CloseSession(context.container.open_unit_of_work)(session_id, user_id=access.user.id)


@router.post("/password", status_code=HTTPStatus.NO_CONTENT)
def change_password(data: ChangePasswordInput, access: CurrentAccess, context: Context) -> None:
    ChangePassword(context.container.open_unit_of_work, context.services.password_replacement)(
        access,
        current_password=data.current_password.get_secret_value(),
        password=data.password.get_secret_value(),
    )
