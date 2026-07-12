"""
API request and response schemas.

Architecture Decision:
- Pydantic v2 for validation and serialization
- Separate schemas for requests and responses
- Domain models never exposed directly; always mapped through schemas
- Consistent error response structure
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = "healthy"
    version: str
    timestamp: datetime

    model_config = {"json_schema_extra": {"example": {"status": "healthy", "version": "1.0.0", "timestamp": "2024-01-01T00:00:00Z"}}}


class StatusResponse(BaseModel):
    """System status response."""

    status: str
    version: str
    environment: str
    database_connected: bool
    last_sync: datetime | None = None
    total_documents: int = 0
    total_faqs: int = 0

    model_config = {"json_schema_extra": {"example": {"status": "operational", "version": "1.0.0", "environment": "production", "database_connected": True, "total_documents": 150}}}


class ChatRequest(BaseModel):
    """Chat message request."""

    query: str = Field(..., min_length=1, max_length=2000, description="User question")
    session_id: str | None = Field(default=None, description="Conversation session ID")

    @field_validator("query")
    @classmethod
    def strip_query(cls, v: str) -> str:
        return v.strip()


class ChatResponse(BaseModel):
    """Chat message response."""

    query: str
    answer: str
    source: str = "unknown"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    session_id: str | None = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"json_schema_extra": {"example": {"query": "What is the refund policy?", "answer": "Refunds are processed within 5-7 business days.", "source": "faq", "confidence": 0.95}}}


class SyncRequest(BaseModel):
    """Sync trigger request."""

    folder_id: str | None = Field(default=None, description="Override default Drive folder")
    full_sync: bool = Field(default=False, description="Force full sync ignoring last timestamp")


class SyncResponse(BaseModel):
    """Sync operation response."""

    sync_id: str
    status: str
    message: str
    files_processed: int = 0
    files_added: int = 0
    files_updated: int = 0
    files_failed: int = 0
    started_at: datetime
    completed_at: datetime | None = None


class DocumentListItem(BaseModel):
    """Document list item."""

    public_id: str
    filename: str
    file_type: str
    source: str
    modified_time: datetime
    chunk_count: int
    created_at: datetime


class DocumentListResponse(BaseModel):
    """Paginated document list response."""

    items: list[DocumentListItem]
    total: int
    limit: int
    offset: int


class DocumentDetailResponse(BaseModel):
    """Detailed document response."""

    public_id: str
    file_id: str
    filename: str
    file_type: str
    source: str
    mime_type: str
    modified_time: datetime
    chunk_count: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DeleteResponse(BaseModel):
    """Delete operation response."""

    success: bool
    message: str
    deleted_id: str | None = None


class ErrorResponse(BaseModel):
    """Standardized error response."""

    error: str
    detail: str | None = None
    status_code: int
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    path: str | None = None

    model_config = {"json_schema_extra": {"example": {"error": "Not Found", "detail": "Document not found", "status_code": 404}}}
