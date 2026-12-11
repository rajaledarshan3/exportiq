from functools import lru_cache
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT_DIR / "backend"
UPLOAD_DIR = BACKEND_DIR / "uploads"
REPORTS_DIR = BACKEND_DIR / "uploads" / "reports"
KNOWLEDGE_BASE_DIR = ROOT_DIR / "knowledge_base"
SAMPLE_DOCS_DIR = ROOT_DIR / "sample_documents"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "ExportIQ"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"

    # Security & AI
    GEMINI_API_KEY: str = ""
    GEMINI_CHAT_MODEL: str = "gemini-2.5-flash"
    GEMINI_EMBEDDING_MODEL: str = "text-embedding-004"

    # PostgreSQL (strictly PostgreSQL + pgvector)
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/exportiq"

    # Upload limits & CORS
    MAX_UPLOAD_SIZE_MB: int = 15
    ALLOWED_ORIGIN: str = "http://localhost:5173"

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def gemini_configured(self) -> bool:
        return bool(self.GEMINI_API_KEY and self.GEMINI_API_KEY.strip())


@lru_cache()
def get_settings() -> Settings:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    KNOWLEDGE_BASE_DIR.mkdir(parents=True, exist_ok=True)
    SAMPLE_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    return Settings()


def reload_settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()
