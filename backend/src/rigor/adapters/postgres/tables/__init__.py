"""Importar este paquete registra todas las tablas en `Base.metadata`."""

from rigor.adapters.postgres.tables import (
    accounts,
    bibliography,
    citations,
    evaluation,
    operations,
    projects,
    reviews,
    sources,
    verdicts,
)
from rigor.adapters.postgres.tables.base import Base

__all__ = [
    "Base",
    "accounts",
    "bibliography",
    "citations",
    "evaluation",
    "operations",
    "projects",
    "reviews",
    "sources",
    "verdicts",
]
