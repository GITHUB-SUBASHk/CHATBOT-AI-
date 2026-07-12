"""
Synchronization endpoints.

Architecture Decision:
- Sync endpoint triggers background sync job
- Returns immediately with sync ID for polling
- Idempotent: multiple calls create separate sync logs
"""

from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from app.api.dependencies import SessionDep, SyncServiceDep
from app.api.schemas import ErrorResponse, SyncRequest, SyncResponse
from app.scheduler.sync_service import SyncService
from app.utils.exceptions import SyncError
from app.utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/sync", tags=["sync"])


async def _run_sync(
    sync_service: SyncService,
    folder_id: str | None,
    full_sync: bool,
) -> None:
    """Background task to run sync."""
    try:
        await sync_service.sync(folder_id=folder_id, full_sync=full_sync)
    except Exception as e:
        logger.error(f"Background sync failed: {e}")


@router.post("", response_model=SyncResponse)
async def trigger_sync(
    request: SyncRequest,
    background_tasks: BackgroundTasks,
    session: SessionDep,
    sync_service: SyncServiceDep,
) -> SyncResponse:
    """
    Trigger a Google Drive synchronization.

    The sync runs as a background task. Check /status for progress.

    Args:
        request: Sync configuration
        background_tasks: FastAPI background task manager
        session: Database session
        sync_service: Sync service instance

    Returns:
        SyncResponse with sync ID and status
    """
    try:
        # Start sync in background
        background_tasks.add_task(
            _run_sync,
            sync_service,
            request.folder_id,
            request.full_sync,
        )

        # Create initial sync log
        from app.core.models import SyncLog
        from app.database.repositories import SyncLogRepository

        sync_repo = SyncLogRepository(session)
        sync_log = SyncLog(
            sync_type="full" if request.full_sync else "incremental",
            status="running",
        )
        sync_log = await sync_repo.create(sync_log)
        await session.commit()

        logger.info(f"Sync triggered: {sync_log.public_id}")

        return SyncResponse(
            sync_id=sync_log.public_id,
            status="running",
            message="Synchronization started in background",
            started_at=sync_log.started_at,
        )

    except Exception as e:
        logger.error(f"Failed to trigger sync: {e}")
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to trigger sync: {str(e)}",
        )


@router.get("/status/{sync_id}", response_model=SyncResponse)
async def get_sync_status(
    sync_id: str,
    session: SessionDep,
) -> SyncResponse:
    """
    Get status of a specific sync operation.

    Args:
        sync_id: Public ID of the sync log
        session: Database session

    Returns:
        SyncResponse with current status
    """
    from app.database.repositories import SyncLogRepository

    sync_repo = SyncLogRepository(session)
    sync_log = await sync_repo.get_by_public_id(sync_id)

    if not sync_log:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sync log {sync_id} not found",
        )

    return SyncResponse(
        sync_id=sync_log.public_id,
        status=sync_log.status,
        message="Sync status retrieved",
        files_processed=sync_log.files_processed,
        files_added=sync_log.files_added,
        files_updated=sync_log.files_updated,
        files_failed=sync_log.files_failed,
        started_at=sync_log.started_at,
        completed_at=sync_log.completed_at,
    )
