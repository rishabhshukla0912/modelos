"""SQLite engine and session factory."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from storage.models import Base

_engine = None
_Session = None


def database_url() -> str:
    return os.getenv("DATABASE_URL", "sqlite:///./modelos.db")


def get_engine():
    global _engine, _Session
    if _engine is None:
        url = database_url()
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        _engine = create_engine(url, connect_args=connect_args)
        _Session = sessionmaker(bind=_engine, expire_on_commit=False)
        Base.metadata.create_all(_engine)
    return _engine


def session() -> Session:
    get_engine()
    assert _Session is not None
    return _Session()


def reset_engine() -> None:
    """Drop the cached engine. Tests use this after pointing DATABASE_URL at a temp file."""
    global _engine, _Session
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _Session = None
