"""
FastAPI application factory.

Architecture Decision:
- Lifespan events for startup/shutdown (replaces deprecated on_event)
- Global exception handlers map domain exceptions to HTTP responses
- CORS configured for frontend integration
- OpenAPI docs enabled in non-production environments
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import api_router
from app.api.schemas import ErrorResponse
from app.config.settings import get_settings
from app.core.models import Base
from app.database.session import engine
from app.utils.exceptions import (
    AuthenticationError,
    DocumentNotFoundError,
    DriveConnectionError,
    FAQNotFoundError,
    SyncError,
)
from app.utils.logging_config import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.

    Startup:
    - Configure logging
    - Create database tables

    Shutdown:
    - Dispose database engine
    """
    settings = get_settings()

    # Startup
    configure_logging(settings)
    logger.info(f"Starting {settings.app_name} v{settings.app_version}")

    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables initialized")

    yield

    # Shutdown
    await engine.dispose()
    logger.info("Application shutdown complete")


def create_app() -> FastAPI:
    """
    Application factory pattern.

    Returns:
        Configured FastAPI application
    """
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Enterprise Knowledge Chatbot API",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        lifespan=lifespan,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Configure appropriately for production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include API routes
    app.include_router(api_router, prefix="/api/v1")

    # Global exception handlers
    @app.exception_handler(DocumentNotFoundError)
    async def document_not_found_handler(request: Request, exc: DocumentNotFoundError):
        return JSONResponse(
            status_code=404,
            content=ErrorResponse(
                error="Document Not Found",
                detail=str(exc),
                status_code=404,
                path=str(request.url.path),
            ).model_dump(),
        )

    @app.exception_handler(FAQNotFoundError)
    async def faq_not_found_handler(request: Request, exc: FAQNotFoundError):
        return JSONResponse(
            status_code=404,
            content=ErrorResponse(
                error="FAQ Not Found",
                detail=str(exc),
                status_code=404,
                path=str(request.url.path),
            ).model_dump(),
        )

    @app.exception_handler(AuthenticationError)
    async def auth_error_handler(request: Request, exc: AuthenticationError):
        return JSONResponse(
            status_code=401,
            content=ErrorResponse(
                error="Authentication Failed",
                detail=str(exc),
                status_code=401,
                path=str(request.url.path),
            ).model_dump(),
        )

    @app.exception_handler(DriveConnectionError)
    async def drive_error_handler(request: Request, exc: DriveConnectionError):
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                error="Drive Service Unavailable",
                detail=str(exc),
                status_code=503,
                path=str(request.url.path),
            ).model_dump(),
        )

    @app.exception_handler(SyncError)
    async def sync_error_handler(request: Request, exc: SyncError):
        return JSONResponse(
            status_code=500,
            content=ErrorResponse(
                error="Synchronization Failed",
                detail=str(exc),
                status_code=500,
                path=str(request.url.path),
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception")
        return JSONResponse(
            status_code=500,
            content=ErrorResponse(
                error="Internal Server Error",
                detail="An unexpected error occurred" if settings.is_production else str(exc),
                status_code=500,
                path=str(request.url.path),
            ).model_dump(),
        )

    return app


app = create_app()
