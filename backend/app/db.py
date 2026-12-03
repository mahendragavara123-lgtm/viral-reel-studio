import os
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

_settings = get_settings()
engine = create_engine(_settings.database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)
# The RQ worker forks a child process per job. A forked child must never reuse the parent's pooled connections
# (two processes on one socket -> "prepared statement already exists" / corrupted results), so the child drops
# them without closing (closing would break the parent's) and opens its own.
os.register_at_fork(after_in_child=lambda: engine.dispose(close=False))
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
