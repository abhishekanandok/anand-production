"""FastAPI application entrypoint for AI Creator Studio."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import router as api_v1_router
from app.config import Settings, get_settings
from app.core.exceptions import StudioError
from app.core.storage import StorageService
from app.database import DatabaseBackend, MongoDatabase
from app.providers.registry import ProviderRegistry
from app.repositories.render_repo import RenderRepository
from app.repositories.studio_repo import ProjectRepository
from app.services.builtin_skills import seed_builtin_skills

logger = logging.getLogger(__name__)


def _configure_console_logging() -> None:
    """Ensure live studio/video preparation INFO logs print clearly in the terminal."""
    app_logger = logging.getLogger("app")
    app_logger.setLevel(logging.INFO)
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%H:%M:%S")
        )
        app_logger.addHandler(handler)


def create_app(
    *,
    settings: Settings | None = None,
    db_backend: DatabaseBackend | None = None,
) -> FastAPI:
    """Create configured FastAPI app with optional injected settings/DB for tests."""
    _configure_console_logging()
    resolved_settings = settings or get_settings()
    resolved_db = db_backend or MongoDatabase(resolved_settings)
    storage = StorageService(resolved_settings.storage_root_path)
    registry = ProviderRegistry(resolved_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        storage.ensure_base_dirs()
        try:
            await resolved_db.connect()
            await resolved_db.ensure_indexes()
            await ProjectRepository(resolved_db).sync_provider_configurations(
                registry.get_all_task_statuses()
            )
            await RenderRepository(resolved_db).recover_interrupted_jobs()
            seeded = await seed_builtin_skills(resolved_db)
            logger.info(
                "[Studio] Backend ready (default_provider=%s, db=%s, seeded_skills=%d).",
                resolved_settings.default_ai_provider,
                resolved_settings.mongodb_db_name,
                seeded,
            )
        except Exception as exc:
            # Allow app startup so /providers/status & clear 503 diagnostics remain accessible
            logger.warning("Startup database initialization skipped/failed: %s", exc)
        yield
        await resolved_db.close()

    app = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.db = resolved_db
    app.state.storage = storage
    app.state.provider_registry = registry

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[resolved_settings.frontend_url, "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(StudioError)
    async def handle_studio_error(_request: Request, exc: StudioError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                    "recovery_hint": exc.recovery_hint,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Invalid request payload or parameters.",
                    "details": {"errors": jsonable_encoder(exc.errors())},
                    "recovery_hint": "Fix the highlighted fields and resubmit.",
                }
            },
        )

    app.include_router(api_v1_router)
    return app


app = create_app()
