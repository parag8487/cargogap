"""Engine and session construction."""

from __future__ import annotations

from sqlalchemy import Engine, NullPool, create_engine
from sqlalchemy.orm import Session, sessionmaker

type SessionFactory = sessionmaker[Session]


def build_engine(database_url: str, *, pool: bool = True) -> Engine:
    """Without a pool, no connection stays open to keep a sleeping host awake."""
    if not pool:
        return create_engine(database_url, poolclass=NullPool)
    return create_engine(database_url, pool_pre_ping=True)


def build_session_factory(engine: Engine) -> SessionFactory:
    return sessionmaker(engine, expire_on_commit=False)
