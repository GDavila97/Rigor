import structlog
from fastapi import FastAPI

from rigor.api.health import router as health_router
from rigor.config import Settings, load_settings
from rigor.logs import configure_logging
from rigor.monitoring import configure_monitoring


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    monitoring_enabled = configure_monitoring(settings.sentry_dsn)

    app = FastAPI(title="Rigor")
    app.include_router(health_router)

    structlog.get_logger(__name__).info(
        "Aplicación iniciada", monitoring_enabled=monitoring_enabled
    )
    return app
