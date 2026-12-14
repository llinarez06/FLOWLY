"""SQLAlchemy engine, session and Base.

Every request opens a session, sets ``app.current_tenant`` so RLS
policies apply, and closes it in the dependency teardown.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_recycle=settings.DB_POOL_RECYCLE,
    pool_timeout=settings.DB_POOL_TIMEOUT,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def set_current_tenant(session: Session, tenant_id: UUID | None) -> None:
    """Bind the session to a tenant so PostgreSQL RLS policies filter rows.

    ``set_config(..., true)`` is transaction-scoped, so the tenant is also kept
    in ``session.info`` and re-applied at the start of every new transaction
    (after a ``commit()``), see ``_reapply_tenant``.
    """
    session.info["tenant_id"] = tenant_id
    if tenant_id is None:
        session.execute(text("SELECT set_config('app.current_tenant', '', true)"))
    else:
        session.execute(
            text("SELECT set_config('app.current_tenant', :tid, true)"),
            {"tid": str(tenant_id)},
        )


@contextmanager
def session_scope(tenant_id: UUID | None = None) -> Iterator[Session]:
    """Context manager for scripts / seed / workers outside FastAPI."""
    session = SessionLocal()
    try:
        set_current_tenant(session, tenant_id)
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@event.listens_for(engine, "connect")
def _set_utc_timezone(dbapi_connection, connection_record) -> None:  # type: ignore[no-untyped-def]
    with dbapi_connection.cursor() as cur:
        cur.execute("SET TIME ZONE 'UTC'")


@event.listens_for(Session, "after_begin")
def _reapply_tenant(session, transaction, connection) -> None:  # type: ignore[no-untyped-def]
    tenant_id = session.info.get("tenant_id")
    if tenant_id is not None:
        connection.execute(
            text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": str(tenant_id)}
        )
