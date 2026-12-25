from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, Enum, ForeignKey, MetaData
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from rigor.domain.validation import JsonObject

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {  # noqa: RUF012
        datetime: DateTime(timezone=True),
        JsonObject: JSONB,
    }


class Identified:
    id: Mapped[UUID] = mapped_column(primary_key=True, sort_order=-1)


def enum_type(enumeration: type[StrEnum], name: str) -> Enum:
    return Enum(
        enumeration,
        name=name,
        values_callable=lambda members: [member.value for member in members],
    )


def parent(
    target: str, *, index: bool = False, unique: bool = False, primary_key: bool = False
) -> Mapped[UUID]:
    """Llave foránea hacia el dueño de la fila: al borrarlo, la fila se borra con él."""
    return mapped_column(
        ForeignKey(target, ondelete="CASCADE"),
        index=index,
        unique=unique,
        primary_key=primary_key,
    )
