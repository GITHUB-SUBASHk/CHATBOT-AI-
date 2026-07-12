"""
Document management endpoints.

Architecture Decision:
- CRUD operations for documents
- Soft delete (is_active flag) for data integrity
- Pagination on list endpoint
"""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.dependencies import DocumentRepoDep, SessionDep
from app.api.schemas import (
    DeleteResponse,
    DocumentDetailResponse,
    DocumentListResponse,
    ErrorResponse,
)
from app.utils.exceptions import DocumentNotFoundError
from app.utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    session: SessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> DocumentListResponse:
    """
    List all active documents.

    Args:
        session: Database session
        limit: Number of items per page
        offset: Pagination offset

    Returns:
        Paginated list of documents
    """
    from app.database.repositories import DocumentRepository

    repo = DocumentRepository(session)
    docs = await repo.list_all(limit=limit, offset=offset)
    total = len(await repo.list_all(limit=10000))

    items = [
        DocumentListItem(
            public_id=doc.public_id,
            filename=doc.filename,
            file_type=doc.file_type,
            source=doc.source,
            modified_time=doc.modified_time,
            chunk_count=doc.chunk_count,
            created_at=doc.created_at,
        )
        for doc in docs
    ]

    return DocumentListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{public_id}", response_model=DocumentDetailResponse)
async def get_document(
    public_id: str,
    session: SessionDep,
) -> DocumentDetailResponse:
    """
    Get detailed information about a specific document.

    Args:
        public_id: Document public UUID
        session: Database session

    Returns:
        Document details
    """
    from app.database.repositories import DocumentRepository

    repo = DocumentRepository(session)
    doc = await repo.get_by_public_id(public_id)

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {public_id} not found",
        )

    return DocumentDetailResponse(
        public_id=doc.public_id,
        file_id=doc.file_id,
        filename=doc.filename,
        file_type=doc.file_type,
        source=doc.source,
        mime_type=doc.mime_type,
        modified_time=doc.modified_time,
        chunk_count=doc.chunk_count,
        is_active=doc.is_active,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.delete("/{public_id}", response_model=DeleteResponse)
async def delete_document(
    public_id: str,
    session: SessionDep,
) -> DeleteResponse:
    """
    Soft delete a document by its public ID.

    Args:
        public_id: Document public UUID
        session: Database session

    Returns:
        Delete confirmation
    """
    from app.database.repositories import DocumentRepository

    repo = DocumentRepository(session)
    doc = await repo.get_by_public_id(public_id)

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {public_id} not found",
        )

    try:
        await repo.delete(doc.pk)
        await session.commit()

        logger.info(f"Document soft-deleted: {public_id}")

        return DeleteResponse(
            success=True,
            message=f"Document {doc.filename} deleted successfully",
            deleted_id=public_id,
        )
    except Exception as e:
        await session.rollback()
        logger.error(f"Failed to delete document {public_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document: {str(e)}",
        )
