"""
Database initialization helper for ExportIQ.
Creates the 'exportiq' database if missing (without touching ProcureAI or other DBs),
initializes tables via SQLAlchemy, and reports pgvector status.
"""
import sys
from pathlib import Path
from urllib.parse import urlparse

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database.session import check_and_init_database


def ensure_database_exists(database_url: str) -> None:
    parsed = urlparse(database_url.replace("+psycopg2", ""))
    db_name = parsed.path.lstrip("/") or "exportiq"
    user = parsed.username or "postgres"
    password = parsed.password or ""
    host = parsed.hostname or "localhost"
    port = parsed.port or 5432

    conn = psycopg2.connect(
        dbname="postgres",
        user=user,
        password=password,
        host=host,
        port=port,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
            exists = cur.fetchone()
            if not exists:
                cur.execute(f'CREATE DATABASE "{db_name}"')
                print(f"[ExportIQ] Created database '{db_name}'.")
            else:
                print(f"[ExportIQ] Database '{db_name}' already exists.")
    finally:
        conn.close()


if __name__ == "__main__":
    settings = get_settings()
    try:
        ensure_database_exists(settings.DATABASE_URL)
        status = check_and_init_database()
        print("[ExportIQ] Database status:", status)
        if not status.get("pgvector_enabled"):
            print(
                "\n[NOTICE] pgvector extension is not installed on your PostgreSQL server.\n"
                "ExportIQ is storing embeddings in PostgreSQL JSONB fallback mode.\n"
                "To enable native pgvector similarity search on Windows PostgreSQL 18:\n"
                "  1. Build or obtain pgvector (vector.dll, vector.control, vector--*.sql) for PostgreSQL 18 x64.\n"
                "  2. Copy vector.dll -> C:\\Program Files\\PostgreSQL\\18\\lib\\\n"
                "  3. Copy vector.control and vector--*.sql -> C:\\Program Files\\PostgreSQL\\18\\share\\extension\\\n"
                "  4. Run: CREATE EXTENSION IF NOT EXISTS vector; in the exportiq database.\n"
                "Or use Docker Compose (pgvector/pgvector:pg17) where pgvector is preinstalled."
            )
    except Exception as exc:
        print(f"[ExportIQ] Could not initialize PostgreSQL database: {exc}")
        sys.exit(1)
