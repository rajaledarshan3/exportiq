from __future__ import annotations

import logging
from typing import Generator, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from app.core.config import get_settings

logger = logging.getLogger(__name__)

Base = declarative_base()

_engine = None
_SessionLocal = None
_db_status = {
    "connected": False,
    "database_name": "exportiq",
    "pgvector_available": False,
    "pgvector_enabled": False,
    "error": None,
}


def get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_engine(
            settings.DATABASE_URL,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            connect_args={"connect_timeout": 3},
        )
    return _engine


def reset_engine():
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def get_session_local():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    SessionLocal = get_session_local()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_status() -> dict:
    return dict(_db_status)


def check_and_init_database() -> dict:
    """
    Verify PostgreSQL connectivity, detect pgvector availability,
    create all relational tables, and optionally upgrade vector_embeddings
    to native pgvector VECTOR(768) when available.
    """
    global _db_status
    settings = get_settings()
    engine = get_engine()

    try:
        with engine.connect() as conn:
            db_name = conn.execute(text("SELECT current_database()")).scalar()
            _db_status["connected"] = True
            _db_status["database_name"] = db_name
            _db_status["error"] = None

            # Check if pgvector extension is installed on this PostgreSQL server
            avail = conn.execute(
                text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
            ).scalar()
            _db_status["pgvector_available"] = bool(avail)

            if avail:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                conn.commit()
                _db_status["pgvector_enabled"] = True
            else:
                _db_status["pgvector_enabled"] = False
                logger.warning(
                    "pgvector extension is not installed on this PostgreSQL server. "
                    "Using PostgreSQL JSONB embedding storage fallback until pgvector is installed."
                )

        # Import models so metadata is populated before create_all
        from app.models import models  # noqa: F401

        Base.metadata.create_all(bind=engine)

        # If pgvector is enabled, ensure native VECTOR(768) column and HNSW index exist
        if _db_status["pgvector_enabled"]:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE vector_embeddings "
                        "ADD COLUMN IF NOT EXISTS embedding VECTOR(768)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS idx_vector_embeddings_hnsw "
                        "ON vector_embeddings USING hnsw (embedding vector_cosine_ops)"
                    )
                )

    except Exception as exc:
        _db_status["connected"] = False
        _db_status["pgvector_enabled"] = False
        _db_status["error"] = str(exc)
        logger.error("PostgreSQL initialization failed: %s", exc)

    return get_db_status()
