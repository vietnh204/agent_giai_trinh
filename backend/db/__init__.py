"""Database layer — SQLite (stdlib in Python 3.11) via SQLAlchemy & Vector Repository.

Stores cases, versions, explanations, evidence, analyses, and reviews.
Designed so SQLite works for demo and PostgreSQL can be swapped in by
changing ``DATABASE_URL`` in ``.env``.
"""
from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import get_settings


class Base(DeclarativeBase):
    """SQLAlchemy declarative base wired to ``schemas.tables`` Pydantic row models.

    Each ORM model declares the matching row class via the ``__row_class__``
    attribute (set in ``backend.db.models``) so instances round-trip through
    the schema layer::

        row = case_orm.to_row()                 # ORM -> schemas.tables.CasesRow
        case_orm = CaseORM.from_row(row)        # schemas.tables.CasesRow -> ORM
    """

    __row_class__: type | None = None

    def to_row(self):
        """Convert this ORM instance to its matching Pydantic table row schema."""
        row_cls = self.__row_class__
        if row_cls is None:
            raise TypeError(
                f"{type(self).__name__} has no mapped table row schema (__row_class__)"
            )
        return row_cls(**{field: getattr(self, field) for field in row_cls.model_fields})

    @classmethod
    def from_row(cls, row):
        """Build an ORM instance from a Pydantic table row schema (excludes ``id``)."""
        row_cls = getattr(cls, "__row_class__", None)
        if row_cls is None:
            raise TypeError(
                f"{cls.__name__} has no mapped table row schema (__row_class__)"
            )
        if not isinstance(row, row_cls):
            raise TypeError(f"Expected {row_cls.__name__}, got {type(row).__name__}")
        data = {k: v for k, v in row.model_dump().items() if k != "id"}
        return cls(**data)


_engine = None
_SessionFactory: sessionmaker[Session] | None = None


def get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        connect_args = {}
        if settings.database_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        _engine = create_engine(settings.database_url, connect_args=connect_args)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
    return _SessionFactory


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Provide a transactional scope around a series of operations."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Create all tables (call at app startup)."""
    import backend.db.models  # noqa: F401 — register models
    Base.metadata.create_all(bind=get_engine())


from backend.db.repository import CaseRepository, ChatRepository
from backend.db.vector_store import PolicyVectorRepository

# Import models so they are registered with SQLAlchemy Base metadata
from backend.db.models import (
    TicketORM,
    AgentSuggestionORM,
    TicketReviewORM,
    EvidenceOcrORM,
    ChatSessionORM,
    ChatMessageORM,
)  # noqa: F401

__all__ = [
    "Base",
    "get_engine",
    "get_session_factory",
    "session_scope",
    "init_db",
    "CaseRepository",
    "ChatRepository",
    "PolicyVectorRepository",
    "TicketORM",
    "AgentSuggestionORM",
    "TicketReviewORM",
    "EvidenceOcrORM",
    "ChatSessionORM",
    "ChatMessageORM",
]
