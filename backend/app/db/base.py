"""SQLAlchemy declarative base for BABLOO models."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared declarative base compatible with SQLite and PostgreSQL."""

    pass
