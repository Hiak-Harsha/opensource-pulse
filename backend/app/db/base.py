"""SQLAlchemy 2.0 declarative base and common timestamp helpers."""

from datetime import UTC, datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import DeclarativeBase


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for all OpenSource Pulse ORM models."""

    type_annotation_map = {
        datetime: DateTime(timezone=True),
    }
