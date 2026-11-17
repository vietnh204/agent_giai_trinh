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
    pass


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
