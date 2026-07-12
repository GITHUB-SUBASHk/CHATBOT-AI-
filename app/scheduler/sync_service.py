"""
Synchronization service for Google Drive integration.

Architecture Decision:
- Orchestrates auth → list → download → process → store flow
- Tracks sync state in SyncLog for idempotency
- Processes files in batches to manage memory
- Handles partial failures gracefully
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import Settings, get_settings
from app.core.models import Document, DocumentChunk, SyncLog
from app.database.repositories import (
    DocumentChunkRepository,
    DocumentRepository,
    SyncLogRepository,
)
from app.drive.auth import GoogleAuthManager
from app.drive.connector import DriveConnector, DriveFile
from app.parser.processor import DocumentProcessor
from app.utils.exceptions import DocumentParseError, DriveConnectionError, SyncError
from app.utils.logging_config import get_logger

logger = get_logger(__name__)


class SyncService:
    """
    Service that synchronizes documents from Google Drive to local database.

    Workflow:
    1. Authenticate with Google
    2. Check Drive for modified files
    3. Download changed files
    4. Extract text and chunk
    5. Store in SQLite
    6. Log sync results
    """

    def __init__(
        self,
        session: AsyncSession,
        drive_connector: DriveConnector | None = None,
        document_processor: DocumentProcessor | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._drive = drive_connector or DriveConnector(settings=self._settings)
        self._processor = document_processor or DocumentProcessor()
        self._doc_repo = DocumentRepository(session)
        self._chunk_repo = DocumentChunkRepository(session)
        self._sync_repo = SyncLogRepository(session)

    async def sync(
        self,
        folder_id: str | None = None,
        full_sync: bool = False,
    ) -> SyncLog:
        """
        Execute a synchronization run.

        Args:
            folder_id: Specific folder to sync (defaults to configured folder)
            full_sync: If True, ignore last sync timestamp

        Returns:
            SyncLog entry with results
        """
        folder_id = folder_id or self._settings.drive_folder_id

        # Create sync log entry
        sync_log = SyncLog(sync_type="full" if full_sync else "incremental", status="running")
        sync_log = await self._sync_repo.create(sync_log)

        try:
            # Determine last sync time for incremental
            last_sync = None
            if not full_sync:
                latest_log = await self._sync_repo.get_latest()
                if latest_log and latest_log.status == "completed":
                    last_sync = latest_log.started_at

            logger.info(f"Starting sync. Last sync: {last_sync}, Folder: {folder_id}")

            # List modified files
            files = await self._drive.detect_modified_files(
                last_sync=last_sync, folder_id=folder_id
            )

            sync_log.files_processed = len(files)
            logger.info(f"Found {len(files)} files to process")

            # Process each file
            for drive_file in files:
                if not drive_file.is_supported:
                    logger.debug(f"Skipping unsupported file: {drive_file.name}")
                    continue

                try:
                    success = await self._process_file(drive_file)
                    if success:
                        sync_log.files_updated += 1
                    else:
                        sync_log.files_added += 1
                except Exception as e:
                    logger.error(f"Failed to process {drive_file.name}: {e}")
                    sync_log.files_failed += 1

            # Mark sync as completed
            sync_log.status = "completed"
            sync_log.completed_at = datetime.now(timezone.utc)
            await self._sync_repo.update(sync_log)

            logger.info(
                f"Sync completed. Added: {sync_log.files_added}, "
                f"Updated: {sync_log.files_updated}, Failed: {sync_log.files_failed}"
            )

        except Exception as e:
            sync_log.status = "failed"
            sync_log.error_message = str(e)
            sync_log.completed_at = datetime.now(timezone.utc)
            await self._sync_repo.update(sync_log)
            logger.error(f"Sync failed: {e}")
            raise SyncError(f"Synchronization failed: {e}") from e

        return sync_log

    async def _process_file(self, drive_file: DriveFile) -> bool:
        """
        Process a single Drive file.

        Args:
            drive_file: Drive file metadata

        Returns:
            True if file was updated, False if newly added
        """
        # Download file
        download_dir = Path("./downloads")
        local_path = await self._drive.download_file(drive_file, download_dir)

        # Check if document already exists
        existing = await self._doc_repo.get_by_file_id(drive_file.file_id)
        is_update = existing is not None

        # Read and process
        file_type = drive_file.file_type or "txt"
        chunks = self._processor.process(
            file_path=local_path,
            file_id=drive_file.file_id,
            filename=drive_file.name,
            source="google_drive",
            modified_date=drive_file.modified_time,
            file_type=file_type,
        )

        if is_update:
            # Update existing document
            existing.filename = drive_file.name
            existing.modified_time = drive_file.modified_time
            existing.local_path = str(local_path)
            existing.file_type = file_type
            existing.chunk_count = len(chunks)
            await self._doc_repo.update(existing)

            # Delete old chunks and add new ones
            await self._chunk_repo.delete_by_document(existing.id)
            document_id = existing.id
        else:
            # Create new document
            doc = Document(
                file_id=drive_file.file_id,
                filename=drive_file.name,
                source="google_drive",
                file_type=file_type,
                mime_type=drive_file.mime_type,
                modified_time=drive_file.modified_time,
                local_path=str(local_path),
                chunk_count=len(chunks),
            )
            created = await self._doc_repo.create(doc)
            document_id = created.id

        # Create chunks
        chunk_entities = []
        for text_chunk in chunks:
            chunk = DocumentChunk(
                document_id=document_id,
                chunk_index=text_chunk.metadata.chunk_id,
                content=text_chunk.content,
                char_count=text_chunk.metadata.char_count,
                word_count=text_chunk.metadata.word_count,
                metadata_json=text_chunk.metadata.to_dict(),
            )
            chunk_entities.append(chunk)

        if chunk_entities:
            await self._chunk_repo.create_many(chunk_entities)

        logger.info(f"Processed {drive_file.name}: {len(chunks)} chunks")
        return is_update

    async def get_sync_status(self) -> dict[str, Any]:
        """Get current synchronization status."""
        latest = await self._sync_repo.get_latest()
        total_docs = len(await self._doc_repo.list_all(limit=10000))

        return {
            "last_sync": latest.started_at.isoformat() if latest else None,
            "last_sync_status": latest.status if latest else None,
            "total_documents": total_docs,
            "sync_in_progress": latest.status == "running" if latest else False,
        }
