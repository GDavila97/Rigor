from datetime import datetime

from sqlalchemy import ColumnElement
from sqlalchemy.orm import InstrumentedAttribute


def is_dismissed(
    column: InstrumentedAttribute[datetime | None], dismissed: bool
) -> ColumnElement[bool]:
    return column.is_not(None) if dismissed else column.is_(None)
