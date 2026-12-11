from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.database.session import check_and_init_database, get_session_local
from app.services.seed import seed_initial_data

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    status = check_and_init_database()
    if status.get("connected"):
        SessionLocal = get_session_local()
        db = SessionLocal()
        try:
            seed_initial_data(db)
            logger.info("ExportIQ PostgreSQL initialized and seeded.")
        except Exception as exc:
            logger.exception("Seeding failed: %s", exc)
        finally:
            db.close()
    else:
        logger.warning(
            "PostgreSQL is not reachable at startup (%s). API started in diagnostic mode.",
            status.get("error"),
        )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ExportIQ API",
        description="AI-Powered Export Compliance & Intelligence Platform",
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    origins = [
        settings.ALLOWED_ORIGIN,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(set(origins)),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
