from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from core.config import get_settings
from db.models import Base


def _normalize_db_url(url: str) -> str:
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


settings = get_settings()
_db_url = _normalize_db_url(settings.DATABASE_URL)
_connect_args = {"check_same_thread": False} if _db_url.startswith("sqlite") else {}

engine = create_engine(_db_url, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db() -> AsyncGenerator[Session, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@asynccontextmanager
async def get_checkpointer():
    """
    Use SqliteSaver locally (SQLite DATABASE_URL) and PostgresSaver in cloud
    (Postgres DATABASE_URL) so paused HITL runs survive redeploys.
    """
    cfg = get_settings()
    if cfg.is_postgres:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        pg_url = cfg.DATABASE_URL
        if pg_url.startswith("postgres://"):
            pg_url = pg_url.replace("postgres://", "postgresql://", 1)
        async with AsyncPostgresSaver.from_conn_string(pg_url) as saver:
            await saver.setup()
            yield saver
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        sqlite_path = cfg.DATABASE_URL.replace("sqlite:///", "", 1)
        if sqlite_path == ":memory:":
            conn_str = ":memory:"
        else:
            # Keep checkpoints in a dedicated sqlite file next to the main DB
            conn_str = sqlite_path.replace(".db", "_checkpoints.db") if sqlite_path.endswith(".db") else f"{sqlite_path}_checkpoints.db"
        async with AsyncSqliteSaver.from_conn_string(conn_str) as saver:
            yield saver
