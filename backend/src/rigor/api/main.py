from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus

import structlog
from fastapi import FastAPI

from rigor.api.errors import ErrorResponse, register_error_handlers
from rigor.api.health import router as health_router
from rigor.api.projects import router as projects_router
from rigor.bootstrap import build_container
from rigor.config import Settings, load_settings
from rigor.logs import configure_logging
from rigor.monitoring import configure_monitoring


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    monitoring_enabled = configure_monitoring(settings.sentry_dsn)
    container = build_container(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        container.close()

    app = FastAPI(
        title="Rigor",
        lifespan=lifespan,
        responses={HTTPStatus.UNPROCESSABLE_CONTENT: {"model": ErrorResponse}},
    )
    app.state.container = container
    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(projects_router)

    structlog.get_logger(__name__).info(
        "Aplicación iniciada", monitoring_enabled=monitoring_enabled
    )
    return app
