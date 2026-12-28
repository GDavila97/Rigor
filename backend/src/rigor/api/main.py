import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus

import structlog
from fastapi import Depends, FastAPI
from sqlalchemy.exc import DBAPIError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.body_limit import RequestBodyLimitMiddleware
from starlette.middleware.cors import CORSMiddleware

from rigor.api.access import router as access_router
from rigor.api.account import router as account_router
from rigor.api.admin import router as admin_router
from rigor.api.corrections import router as corrections_router
from rigor.api.dependencies import (
    CSRF_HEADER,
    ApiContext,
    limit_requests,
    require_admin,
    require_csrf,
    require_session,
)
from rigor.api.documents import router as documents_router
from rigor.api.errors import ErrorResponse, register_error_handlers
from rigor.api.headers import SecurityHeadersMiddleware
from rigor.api.health import router as health_router
from rigor.api.projects import router as projects_router
from rigor.api.rate_limit import RateLimiter
from rigor.api.signing import Signer
from rigor.application.access.setup import IssueSetupCode
from rigor.bootstrap import build_access_services, build_container, derive_key
from rigor.config import Settings, load_settings
from rigor.logs import configure_logging
from rigor.monitoring import configure_monitoring

# Para las peticiones JSON. La subida de documentos define su propio límite.
MAX_BODY_BYTES = 1024 * 1024


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    monitoring_enabled = configure_monitoring(settings.sentry_dsn)
    context = _build_context(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await run_in_threadpool(_announce_setup_code, context)
        yield
        context.container.close()

    app = FastAPI(
        title="Rigor",
        lifespan=lifespan,
        responses={HTTPStatus.UNPROCESSABLE_CONTENT: {"model": ErrorResponse}},
        # La documentación interactiva carga código de terceros, que la CSP no permite.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.context = context
    register_error_handlers(app, settings.trusted_proxies)
    _add_middleware(app, settings)
    _add_routes(app)

    structlog.get_logger(__name__).info(
        "Aplicación iniciada", monitoring_enabled=monitoring_enabled
    )
    return app


def _build_context(settings: Settings) -> ApiContext:
    container = build_container(settings)
    return ApiContext(
        settings=settings,
        container=container,
        services=build_access_services(settings, container),
        csrf=Signer(derive_key(settings, "csrf")),
        oauth=Signer(derive_key(settings, "oauth")),
        rate_limiter=RateLimiter(settings.auth_requests_per_minute),
    )


def _add_middleware(app: FastAPI, settings: Settings) -> None:
    # Cada uno envuelve a los anteriores. Con `FastAPI(max_body_size=...)`, el límite quedaría por
    # fuera y su respuesta saldría sin las cabeceras de seguridad.
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=MAX_BODY_BYTES)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", CSRF_HEADER],
    )
    app.add_middleware(SecurityHeadersMiddleware, trusted=settings.trusted_proxies)


def _add_routes(app: FastAPI) -> None:
    private = [Depends(require_session), Depends(require_csrf)]
    app.include_router(health_router)
    app.include_router(access_router, dependencies=[Depends(limit_requests), Depends(require_csrf)])
    app.include_router(account_router, dependencies=private)
    app.include_router(projects_router, dependencies=private)
    app.include_router(documents_router, dependencies=private)
    app.include_router(corrections_router, dependencies=private)
    app.include_router(admin_router, dependencies=[*private, Depends(require_admin)])


def _announce_setup_code(context: ApiContext) -> None:
    try:
        code = IssueSetupCode(context.container.open_unit_of_work)()
    except DBAPIError:
        raise RuntimeError(
            "No se pudo consultar la base de datos. Revisa DATABASE_URL y las migraciones"
        ) from None
    if code is None:
        return
    # Directo a la consola: el código no debe pasar por los registros.
    sys.stdout.write(
        "\nRigor todavía no tiene administrador."
        f"\nCódigo de configuración, válido hasta el próximo arranque: {code}\n\n"
    )
    sys.stdout.flush()
