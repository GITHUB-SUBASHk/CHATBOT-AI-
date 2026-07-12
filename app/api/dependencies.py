"""
FastAPI dependency injection setup.

Architecture Decision:
- Dependencies provide database sessions and services
- All dependencies use yield pattern for proper cleanup
- Services are instantiated per-request with injected repositories
- Keeps endpoints thin and testable
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.providers import LLMEngine
from app.chatbot.chat_service import ChatService
from app.chatbot.faq_engine import FAQEngine
from app.chatbot.prompt_builder import PromptBuilder
from app.chatbot.retrieval_pipeline import RetrievalPipeline
from app.config.settings import Settings, get_settings
from app.database.repositories import (
    ConversationHistoryRepository,
    DocumentRepository,
    FAQRepository,
    SyncLogRepository,
)
from app.database.session import get_db_session
from app.embedding.providers import EmbeddingEngine
from app.memory.conversation import ConversationMemory
from app.scheduler.sync_service import SyncService
from app.search.engine import SearchEngine
from app.vector_store.chroma_store import ChromaVectorStore, VectorStore


async def get_session() -> AsyncSession:
    """Get database session dependency."""
    async for session in get_db_session():
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_settings_dep() -> Settings:
    """Get settings dependency."""
    return get_settings()


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


# Embedding & Vector Store
def get_embedding_engine(settings: SettingsDep) -> EmbeddingEngine:
    """Get embedding engine."""
    return EmbeddingEngine(settings)


EmbeddingEngineDep = Annotated[EmbeddingEngine, Depends(get_embedding_engine)]


def get_vector_store(
    embedding_engine: EmbeddingEngineDep,
    settings: SettingsDep,
) -> VectorStore:
    """Get vector store with embedding engine."""
    return ChromaVectorStore(
        collection_name="enterprise_knowledge",
        persist_directory="./chroma_db",
        embedding_engine=embedding_engine,
        settings=settings,
    )


VectorStoreDep = Annotated[VectorStore, Depends(get_vector_store)]


# Search
def get_search_engine(
    session: SessionDep,
    vector_store: VectorStoreDep,
    embedding_engine: EmbeddingEngineDep,
) -> SearchEngine:
    """Get search engine with all dependencies."""
    return SearchEngine(
        session=session,
        vector_store=vector_store,
        embedding_engine=embedding_engine,
    )


SearchEngineDep = Annotated[SearchEngine, Depends(get_search_engine)]


# FAQ
def get_faq_engine(session: SessionDep) -> FAQEngine:
    """Get FAQ engine with database session."""
    return FAQEngine(session)


FAQEngineDep = Annotated[FAQEngine, Depends(get_faq_engine)]


# Memory
def get_memory(session: SessionDep) -> ConversationMemory:
    """Get conversation memory."""
    return ConversationMemory(session=session)


MemoryDep = Annotated[ConversationMemory, Depends(get_memory)]


# LLM
def get_llm_engine(settings: SettingsDep) -> LLMEngine:
    """Get LLM engine."""
    return LLMEngine(settings)


LLMEngineDep = Annotated[LLMEngine, Depends(get_llm_engine)]


# Chat Service
def get_chat_service(
    faq_engine: FAQEngineDep,
    search_engine: SearchEngineDep,
    llm_engine: LLMEngineDep,
    memory: MemoryDep,
) -> ChatService:
    """Get chat service with all dependencies."""
    return ChatService(
        faq_engine=faq_engine,
        search_engine=search_engine,
        llm_engine=llm_engine,
        memory=memory,
    )


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]


# Sync
def get_sync_service(session: SessionDep) -> SyncService:
    """Get sync service with all dependencies."""
    return SyncService(session)


SyncServiceDep = Annotated[SyncService, Depends(get_sync_service)]


# Repositories
def get_document_repo(session: SessionDep) -> DocumentRepository:
    """Get document repository."""
    return DocumentRepository(session)


DocumentRepoDep = Annotated[DocumentRepository, Depends(get_document_repo)]


def get_faq_repo(session: SessionDep) -> FAQRepository:
    """Get FAQ repository."""
    return FAQRepository(session)


FAQRepoDep = Annotated[FAQRepository, Depends(get_faq_repo)]
