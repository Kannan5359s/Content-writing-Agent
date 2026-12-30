"""FastAPI application factory with lifecycle hooks, CORS, and error handling."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.services.errors import ConfigurationError, ContentFlowError
from app.services.events import EventBus
from app.services.llm_client import LLMClient
from app.services.runner import WorkflowRunner
from app.services.search_client import SearchClient
from app.storage.repository import RunRepository
from app.storage.sqlite_repo import SQLiteRunRepository


logger = logging.getLogger(__name__)


def create_app(
    *,
    settings_factory: Callable[[], Settings] = get_settings,
    repository: RunRepository | None = None,
    llm_client_override: LLMClient | None = None,
    search_client_override: SearchClient | None = None,
    enable_checkpointer: bool = True,
) -> FastAPI:
    """Create a configured ContentFlow AI FastAPI instance."""
    settings = settings_factory()
    configure_logging(settings.log_level)

    repo = repository or SQLiteRunRepository(settings.resolved_db_path())
    event_bus = EventBus()
    runner = WorkflowRunner()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await repo.initialize()
        cfg_snapshot = settings_factory().config_status()
        logger.info(
            "contentflow_startup",
            extra={
                "ready": cfg_snapshot["ready"],
                "missing_credentials": cfg_snapshot["missing_credentials"],
                "model": cfg_snapshot["gemini_model"],
            },
        )
        yield
        await runner.shutdown()
        logger.info("contentflow_shutdown")

    app = FastAPI(
        title="ContentFlow AI API",
        version="1.0.0",
        description="Multi-agent editorial intelligence studio powered by LangGraph, FastAPI, Gemini, and Tavily.",
        lifespan=lifespan,
    )

    app.state.settings_factory = settings_factory
    app.state.repository = repo
    app.state.event_bus = event_bus
    app.state.runner = runner
    app.state.llm_client_override = llm_client_override
    app.state.search_client_override = search_client_override
    app.state.enable_checkpointer = enable_checkpointer

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(ConfigurationError)
    async def handle_config_error(_request: Request, exc: ConfigurationError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "detail": {
                    "error": "missing_credentials",
                    "missing_credentials": exc.missing_keys,
                    "message": str(exc),
                }
            },
        )

    @app.exception_handler(ContentFlowError)
    async def handle_domain_error(_request: Request, exc: ContentFlowError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content={"detail": {"error": "workflow_error", "message": str(exc)}},
        )

    app.include_router(router)
    return app


app = create_app()
