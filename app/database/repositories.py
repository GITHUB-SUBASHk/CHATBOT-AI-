"""
Repository pattern implementations.

Architecture Decision:
- Abstract repository interfaces define contracts
- SQLAlchemy implementations handle persistence
- Domain logic does not depend on SQLAlchemy
- Methods return domain entities, not ORM objects directly where possible
- Transactions managed at service layer, not repository
"""

from abc import ABC, abstractmethod
from typing import Any, Generic, TypeVar

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import ConversationHistory, Document, DocumentChunk, FAQ, SyncLog
from app.utils.exceptions import DocumentNotFoundError, FAQNotFoundError

T = TypeVar("T")


class BaseRepository(ABC, Generic[T]):
    """Abstract base repository defining CRUD contract."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @abstractmethod
    async def get_by_id(self, id: int) -> T | None:
        """Get entity by primary key."""
        pass

    @abstractmethod
    async def get_by_public_id(self, public_id: str) -> T | None:
        """Get entity by public UUID."""
        pass

    @abstractmethod
    async def list_all(self, limit: int = 100, offset: int = 0) -> list[T]:
        """List all entities with pagination."""
        pass

    @abstractmethod
    async def create(self, entity: T) -> T:
        """Create a new entity."""
        pass

    @abstractmethod
    async def update(self, entity: T) -> T:
        """Update an existing entity."""
        pass

    @abstractmethod
    async def delete(self, id: int) -> bool:
        """Delete an entity by primary key."""
        pass


class DocumentRepository(BaseRepository[Document]):
    """Repository for Document entities."""

    async def get_by_id(self, id: int) -> Document | None:
        stmt = select(Document).where(Document.id == id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_public_id(self, public_id: str) -> Document | None:
        stmt = select(Document).where(Document.public_id == public_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_file_id(self, file_id: str) -> Document | None:
        """Get document by Google Drive file ID."""
        stmt = select(Document).where(Document.file_id == file_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[Document]:
        stmt = select(Document).where(Document.is_active == True).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, entity: Document) -> Document:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def update(self, entity: Document) -> Document:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def delete(self, id: int) -> bool:
        entity = await self.get_by_id(id)
        if entity is None:
            raise DocumentNotFoundError(f"Document with id {id} not found")
        entity.is_active = False
        await self._session.flush()
        return True

    async def get_by_file_type(self, file_type: str, limit: int = 100) -> list[Document]:
        stmt = (
            select(Document)
            .where(Document.file_type == file_type, Document.is_active == True)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_modified_after(self, timestamp: Any) -> list[Document]:
        """Get documents modified after a given timestamp."""
        stmt = select(Document).where(Document.modified_time > timestamp)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())


class DocumentChunkRepository(BaseRepository[DocumentChunk]):
    """Repository for DocumentChunk entities."""

    async def get_by_id(self, id: int) -> DocumentChunk | None:
        stmt = select(DocumentChunk).where(DocumentChunk.id == id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_public_id(self, public_id: str) -> DocumentChunk | None:
        stmt = select(DocumentChunk).where(DocumentChunk.public_id == public_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[DocumentChunk]:
        stmt = select(DocumentChunk).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_document(self, document_id: int) -> list[DocumentChunk]:
        stmt = select(DocumentChunk).where(DocumentChunk.document_id == document_id)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, entity: DocumentChunk) -> DocumentChunk:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def create_many(self, entities: list[DocumentChunk]) -> list[DocumentChunk]:
        """Bulk create chunks."""
        self._session.add_all(entities)
        await self._session.flush()
        return entities

    async def update(self, entity: DocumentChunk) -> DocumentChunk:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def delete(self, id: int) -> bool:
        entity = await self.get_by_id(id)
        if entity is None:
            return False
        await self._session.delete(entity)
        await self._session.flush()
        return True

    async def delete_by_document(self, document_id: int) -> int:
        """Delete all chunks for a document. Returns count deleted."""
        stmt = select(DocumentChunk).where(DocumentChunk.document_id == document_id)
        result = await self._session.execute(stmt)
        chunks = result.scalars().all()
        for chunk in chunks:
            await self._session.delete(chunk)
        await self._session.flush()
        return len(chunks)


class FAQRepository(BaseRepository[FAQ]):
    """Repository for FAQ entities."""

    async def get_by_id(self, id: int) -> FAQ | None:
        stmt = select(FAQ).where(FAQ.id == id, FAQ.is_active == True)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_public_id(self, public_id: str) -> FAQ | None:
        stmt = select(FAQ).where(FAQ.public_id == public_id, FAQ.is_active == True)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[FAQ]:
        stmt = (
            select(FAQ)
            .where(FAQ.is_active == True)
            .order_by(FAQ.priority.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, entity: FAQ) -> FAQ:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def update(self, entity: FAQ) -> FAQ:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def delete(self, id: int) -> bool:
        entity = await self.get_by_id(id)
        if entity is None:
            raise FAQNotFoundError(f"FAQ with id {id} not found")
        entity.is_active = False
        await self._session.flush()
        return True

    async def search_by_keyword(self, keyword: str) -> list[FAQ]:
        """Search FAQs by keyword in question or keywords field."""
        pattern = f"%{keyword}%"
        stmt = (
            select(FAQ)
            .where(
                FAQ.is_active == True,
                (FAQ.question.ilike(pattern) | FAQ.keywords.ilike(pattern))
            )
            .order_by(FAQ.priority.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())


class SyncLogRepository(BaseRepository[SyncLog]):
    """Repository for SyncLog entities."""

    async def get_by_id(self, id: int) -> SyncLog | None:
        stmt = select(SyncLog).where(SyncLog.id == id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_public_id(self, public_id: str) -> SyncLog | None:
        stmt = select(SyncLog).where(SyncLog.public_id == public_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[SyncLog]:
        stmt = (
            select(SyncLog)
            .order_by(SyncLog.started_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, entity: SyncLog) -> SyncLog:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def update(self, entity: SyncLog) -> SyncLog:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def delete(self, id: int) -> bool:
        entity = await self.get_by_id(id)
        if entity is None:
            return False
        await self._session.delete(entity)
        await self._session.flush()
        return True

    async def get_latest(self) -> SyncLog | None:
        """Get the most recent sync log."""
        stmt = select(SyncLog).order_by(SyncLog.started_at.desc()).limit(1)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()


class ConversationHistoryRepository(BaseRepository[ConversationHistory]):
    """Repository for ConversationHistory entities."""

    async def get_by_id(self, id: int) -> ConversationHistory | None:
        stmt = select(ConversationHistory).where(ConversationHistory.id == id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_public_id(self, public_id: str) -> ConversationHistory | None:
        stmt = select(ConversationHistory).where(ConversationHistory.public_id == public_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[ConversationHistory]:
        stmt = (
            select(ConversationHistory)
            .order_by(ConversationHistory.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_session(self, session_id: str, limit: int = 50) -> list[ConversationHistory]:
        stmt = (
            select(ConversationHistory)
            .where(ConversationHistory.session_id == session_id)
            .order_by(ConversationHistory.created_at.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, entity: ConversationHistory) -> ConversationHistory:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def update(self, entity: ConversationHistory) -> ConversationHistory:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def delete(self, id: int) -> bool:
        entity = await self.get_by_id(id)
        if entity is None:
            return False
        await self._session.delete(entity)
        await self._session.flush()
        return True
