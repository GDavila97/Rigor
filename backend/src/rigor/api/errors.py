from collections.abc import Mapping, Sequence
from http import HTTPStatus

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from rigor.api.headers import apply_security_headers
from rigor.config import IPNetwork
from rigor.domain.errors import (
    ConflictError,
    DomainError,
    ForbiddenError,
    InvalidCredentialsError,
    InvalidTransitionError,
    InvalidValueError,
    NotFoundError,
    TooManyAttemptsError,
    UnauthenticatedError,
)

logger = structlog.get_logger(__name__)

DOMAIN_ERROR_STATUS = {
    NotFoundError: HTTPStatus.NOT_FOUND,
    ConflictError: HTTPStatus.CONFLICT,
    InvalidTransitionError: HTTPStatus.CONFLICT,
    ForbiddenError: HTTPStatus.FORBIDDEN,
    InvalidCredentialsError: HTTPStatus.UNAUTHORIZED,
    UnauthenticatedError: HTTPStatus.UNAUTHORIZED,
}
STATUS_MESSAGES = {
    HTTPStatus.NOT_FOUND: "No se encontró lo solicitado",
    HTTPStatus.CONTENT_TOO_LARGE: "La petición supera el tamaño permitido",
    HTTPStatus.METHOD_NOT_ALLOWED: "Operación no permitida en esta dirección",
}
FIELD_MESSAGES = {
    "missing": "es obligatorio",
    "extra_forbidden": "no se reconoce",
    "string_type": "debe ser texto",
    "uuid_type": "debe ser un identificador válido",
    "uuid_parsing": "debe ser un identificador válido",
    "greater_than_equal": "es menor que el mínimo permitido",
    "less_than_equal": "supera el máximo permitido",
    "json_invalid": "no es JSON válido",
}
REQUEST_LOCATIONS = {"body", "query", "path", "header", "cookie"}


class FieldError(BaseModel):
    field: str
    message: str


class ErrorResponse(BaseModel):
    message: str
    fields: list[FieldError] = []


def register_error_handlers(app: FastAPI, trusted_proxies: Sequence[IPNetwork]) -> None:
    @app.exception_handler(RequestValidationError)
    async def handle_invalid_request(
        _request: Request, error: RequestValidationError
    ) -> JSONResponse:
        # Los errores originales repiten el valor recibido, así que no se devuelven.
        fields = [
            FieldError(
                field=_field_name(issue["loc"]),
                message=FIELD_MESSAGES.get(issue["type"], "no es válido"),
            )
            for issue in error.errors()
        ]
        return _respond(HTTPStatus.UNPROCESSABLE_CONTENT, "La petición no es válida", fields)

    @app.exception_handler(InvalidValueError)
    async def handle_invalid_value(_request: Request, error: InvalidValueError) -> JSONResponse:
        field = FieldError(field=error.field, message=error.reason)
        return _respond(HTTPStatus.UNPROCESSABLE_CONTENT, "La petición no es válida", [field])

    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, error: DomainError) -> JSONResponse:
        status = DOMAIN_ERROR_STATUS.get(type(error), HTTPStatus.BAD_REQUEST)
        return _respond(status, str(error))

    @app.exception_handler(TooManyAttemptsError)
    async def handle_too_many_attempts(
        _request: Request, error: TooManyAttemptsError
    ) -> JSONResponse:
        headers = {"Retry-After": str(error.retry_after_seconds)}
        return _respond(HTTPStatus.TOO_MANY_REQUESTS, str(error), headers=headers)

    @app.exception_handler(HTTPException)
    async def handle_http_error(_request: Request, error: HTTPException) -> JSONResponse:
        status = HTTPStatus(error.status_code)
        message = STATUS_MESSAGES.get(status, "No se pudo completar la petición")
        return _respond(status, message, headers=error.headers)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, _error: Exception) -> JSONResponse:
        # El servidor registra el error aparte, sin su mensaje: ver `logs.describe_exception`.
        response = _respond(HTTPStatus.INTERNAL_SERVER_ERROR, "Ocurrió un error interno")
        # Esta respuesta se envía fuera del middleware que añade las cabeceras.
        apply_security_headers(response.headers, request, trusted_proxies)
        return response


def _field_name(location: Sequence[int | str]) -> str:
    names = [str(part) for part in location if part not in REQUEST_LOCATIONS]
    return ".".join(names) or "body"


def _respond(
    status: HTTPStatus,
    message: str,
    fields: Sequence[FieldError] = (),
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    content = ErrorResponse(message=message, fields=list(fields))
    return JSONResponse(content.model_dump(), status_code=status, headers=headers)
