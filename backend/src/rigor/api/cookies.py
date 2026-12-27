from datetime import datetime

from fastapi import Response

from rigor.domain.validation import utc_now

# `__Host-` obliga al navegador a exigir Secure y Path=/, y a rechazar otros subdominios.
SESSION_COOKIE = "__Host-rigor_session"
CSRF_COOKIE = "__Host-rigor_csrf"
OAUTH_COOKIE = "__Host-rigor_oauth"


def set_session_cookie(response: Response, token: str, expires_at: datetime) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int((expires_at - utc_now()).total_seconds()),
        httponly=True,
        secure=True,
        samesite="strict",
    )


def set_csrf_cookie(response: Response, value: str) -> None:
    response.set_cookie(CSRF_COOKIE, value, httponly=True, secure=True, samesite="strict")


def set_oauth_cookie(response: Response, value: str, max_age: int) -> None:
    # Lax, porque el proveedor devuelve a la persona desde otro sitio.
    response.set_cookie(
        OAUTH_COOKIE, value, max_age=max_age, httponly=True, secure=True, samesite="lax"
    )


def delete_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, httponly=True, secure=True)
