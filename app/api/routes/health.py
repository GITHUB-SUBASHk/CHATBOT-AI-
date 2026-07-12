"""
Health and status endpoints.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import SessionDep
from app.api.schemas import HealthResponse, StatusResponse
from app.config.settings import get_settings
from app.database.repositories import DocumentRepository, FAQRepository, SyncLogRepository
from app.utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """
    Basic health check endpoint.

    Returns:
        HealthResponse with status and version
    """
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        version=settings.app_version,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/status", response_model=StatusResponse)
async def system_status(session: SessionDep) -> StatusResponse:
    """
    Detailed system status endpoint.

    Checks database connectivity and returns system metrics.

    Returns:
        StatusResponse with system state
    """
    settings = get_settings()

    # Check database connectivity
    db_connected = False
    try:
        result = await session.execute(text("SELECT 1"))
        db_connected = result.scalar() == 1
    except Exception as e:
        logger.error(f"Database connectivity check failed: {e}")

    # Get metrics
    total_docs = 0
    total_faqs = 0
    last_sync = None

    try:
        doc_repo = DocumentRepository(session)
        faq_repo = FAQRepository(session)
        sync_repo = SyncLogRepository(session)

        docs = await doc_repo.list_all(limit=1)
        total_docs = len(await doc_repo.list_all(limit=10000))
        total_faqs = len(await faq_repo.list_all(limit=10000))
        latest_sync = await sync_repo.get_latest()
        if latest_sync:
            last_sync = latest_sync.started_at
    except Exception as e:
        logger.error(f"Failed to fetch metrics: {e}")

    return StatusResponse(
        status="operational" if db_connected else "degraded",
        version=settings.app_version,
        environment=settings.environment,
        database_connected=db_connected,
        last_sync=last_sync,
        total_documents=total_docs,
        total_faqs=total_faqs,
    )
