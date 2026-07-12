"""
Google Drive Connector.

Architecture Decision:
- Connector implements the "Adapter" pattern for Google Drive API
- File type detection via MIME types and extensions
- Incremental sync using modifiedTime for efficiency
- Retry logic with exponential backoff for rate limits
- All operations are async-compatible via run_in_executor
"""

import asyncio
import io
import mimetypes
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config.settings import Settings, get_settings
from app.drive.auth import GoogleAuthManager
from app.utils.exceptions import DriveConnectionError
from app.utils.logging_config import get_logger

logger = get_logger(__name__)

# Supported MIME type mappings
MIME_TYPE_MAP = {
    "application/vnd.google-apps.document": "gdoc",
    "application/vnd.google-apps.spreadsheet": "gsheet",
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "text/plain": "txt",
    "text/markdown": "txt",
}

# Export MIME types for Google Workspace files
EXPORT_MIME_TYPES = {
    "gdoc": "text/plain",
    "gsheet": "text/csv",
}


@dataclass
class DriveFile:
    """Represents a file metadata from Google Drive."""

    file_id: str
    name: str
    mime_type: str
    modified_time: datetime
    size: int | None = None
    parents: list[str] | None = None
    web_view_link: str | None = None

    @property
    def file_type(self) -> str | None:
        """Determine normalized file type from MIME type."""
        return MIME_TYPE_MAP.get(self.mime_type)

    @property
    def is_supported(self) -> bool:
        """Check if file type is supported for ingestion."""
        return self.file_type is not None

    @property
    def is_google_workspace(self) -> bool:
        """Check if file is a Google Workspace native file."""
        return self.mime_type.startswith("application/vnd.google-apps.")


class DriveConnector:
    """
    Google Drive API connector for listing, detecting, and downloading files.

    This class encapsulates all Google Drive API interactions, providing
    a clean interface for the sync scheduler and document processors.
    """

    def __init__(
        self,
        auth_manager: GoogleAuthManager | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._auth_manager = auth_manager or GoogleAuthManager(self._settings)
        self._service: Any | None = None

    def _get_service(self) -> Any:
        """Lazy initialization of Drive API service."""
        if self._service is None:
            credentials = self._auth_manager.get_credentials()
            self._service = build("drive", "v3", credentials=credentials, cache_discovery=False)
        return self._service

    @retry(
        retry=retry_if_exception_type(HttpError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def list_folders(
        self, parent_id: str | None = None, page_size: int = 100
    ) -> list[DriveFile]:
        """
        List folders in Google Drive.

        Args:
            parent_id: Parent folder ID (None for root)
            page_size: Number of results per page

        Returns:
            List of DriveFile objects representing folders
        """
        query = "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
        if parent_id:
            query += f" and '{parent_id}' in parents"

        loop = asyncio.get_event_loop()
        service = self._get_service()

        def _execute():
            results = []
            page_token = None
            while True:
                response = (
                    service.files()
                    .list(
                        q=query,
                        spaces="drive",
                        fields="nextPageToken, files(id, name, mimeType, modifiedTime, size, parents, webViewLink)",
                        pageSize=page_size,
                        pageToken=page_token,
                    )
                    .execute()
                )
                results.extend(response.get("files", []))
                page_token = response.get("nextPageToken")
                if not page_token:
                    break
            return results

        try:
            files_data = await loop.run_in_executor(None, _execute)
            return [self._parse_file_data(f) for f in files_data]
        except HttpError as e:
            logger.error(f"Failed to list folders: {e}")
            raise DriveConnectionError(f"Drive API error: {e}") from e

    @retry(
        retry=retry_if_exception_type(HttpError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def list_files(
        self,
        folder_id: str | None = None,
        modified_after: datetime | None = None,
        page_size: int = 100,
    ) -> list[DriveFile]:
        """
        List files in Google Drive, optionally filtered by folder and modification time.

        Args:
            folder_id: Filter by parent folder
            modified_after: Only return files modified after this timestamp
            page_size: Number of results per page

        Returns:
            List of DriveFile objects
        """
        # Build query for supported file types
        mime_types = [f"mimeType = '{mt}'" for mt in MIME_TYPE_MAP.keys()]
        query = f"({' or '.join(mime_types)}) and trashed = false"

        if folder_id:
            query += f" and '{folder_id}' in parents"

        if modified_after:
            iso_time = modified_after.isoformat()
            query += f" and modifiedTime > '{iso_time}'"

        loop = asyncio.get_event_loop()
        service = self._get_service()

        def _execute():
            results = []
            page_token = None
            while True:
                response = (
                    service.files()
                    .list(
                        q=query,
                        spaces="drive",
                        fields="nextPageToken, files(id, name, mimeType, modifiedTime, size, parents, webViewLink)",
                        pageSize=page_size,
                        pageToken=page_token,
                        orderBy="modifiedTime desc",
                    )
                    .execute()
                )
                results.extend(response.get("files", []))
                page_token = response.get("nextPageToken")
                if not page_token:
                    break
            return results

        try:
            files_data = await loop.run_in_executor(None, _execute)
            return [self._parse_file_data(f) for f in files_data]
        except HttpError as e:
            logger.error(f"Failed to list files: {e}")
            raise DriveConnectionError(f"Drive API error: {e}") from e

    def _parse_file_data(self, data: dict[str, Any]) -> DriveFile:
        """Parse raw API response into DriveFile dataclass."""
        modified_time = datetime.fromisoformat(data["modifiedTime"].replace("Z", "+00:00"))
        return DriveFile(
            file_id=data["id"],
            name=data["name"],
            mime_type=data["mimeType"],
            modified_time=modified_time,
            size=int(data.get("size", 0)) if data.get("size") else None,
            parents=data.get("parents"),
            web_view_link=data.get("webViewLink"),
        )

    @retry(
        retry=retry_if_exception_type(HttpError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def download_file(
        self, drive_file: DriveFile, download_dir: Path = Path("./downloads")
    ) -> Path:
        """
        Download a file from Google Drive to local storage.

        For Google Workspace files, exports to a compatible format.
        For binary files (PDF, DOCX, XLSX), downloads directly.

        Args:
            drive_file: DriveFile metadata
            download_dir: Local directory to save file

        Returns:
            Path to downloaded file
        """
        download_dir.mkdir(parents=True, exist_ok=True)

        if drive_file.is_google_workspace:
            return await self._export_workspace_file(drive_file, download_dir)
        else:
            return await self._download_binary_file(drive_file, download_dir)

    async def _export_workspace_file(
        self, drive_file: DriveFile, download_dir: Path
    ) -> Path:
        """Export Google Workspace file to a downloadable format."""
        export_mime = EXPORT_MIME_TYPES.get(drive_file.file_type, "text/plain")
        ext = ".txt" if export_mime == "text/plain" else ".csv"
        local_path = download_dir / f"{drive_file.file_id}{ext}"

        loop = asyncio.get_event_loop()
        service = self._get_service()

        def _execute():
            request = service.files().export_media(fileId=drive_file.file_id, mimeType=export_mime)
            with open(local_path, "wb") as f:
                downloader = MediaIoBaseDownload(f, request)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                    if status:
                        logger.debug(f"Download {drive_file.name}: {int(status.progress() * 100)}%")

        try:
            await loop.run_in_executor(None, _execute)
            logger.info(f"Exported {drive_file.name} to {local_path}")
            return local_path
        except HttpError as e:
            logger.error(f"Failed to export {drive_file.name}: {e}")
            raise DriveConnectionError(f"Export failed: {e}") from e

    async def _download_binary_file(
        self, drive_file: DriveFile, download_dir: Path
    ) -> Path:
        """Download binary file directly."""
        ext = mimetypes.guess_extension(drive_file.mime_type) or ""
        local_path = download_dir / f"{drive_file.file_id}{ext}"

        loop = asyncio.get_event_loop()
        service = self._get_service()

        def _execute():
            request = service.files().get_media(fileId=drive_file.file_id)
            with open(local_path, "wb") as f:
                downloader = MediaIoBaseDownload(f, request)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                    if status:
                        logger.debug(f"Download {drive_file.name}: {int(status.progress() * 100)}%")

        try:
            await loop.run_in_executor(None, _execute)
            logger.info(f"Downloaded {drive_file.name} to {local_path}")
            return local_path
        except HttpError as e:
            logger.error(f"Failed to download {drive_file.name}: {e}")
            raise DriveConnectionError(f"Download failed: {e}") from e

    async def detect_modified_files(
        self, last_sync: datetime | None = None, folder_id: str | None = None
    ) -> list[DriveFile]:
        """
        Detect files modified since last synchronization.

        Args:
            last_sync: Timestamp of last successful sync
            folder_id: Specific folder to monitor

        Returns:
            List of modified DriveFile objects
        """
        return await self.list_files(folder_id=folder_id, modified_after=last_sync)
