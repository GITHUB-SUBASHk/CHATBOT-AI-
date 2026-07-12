"""
Database session management.

Architecture Decision:
- Async engine with aiosqlite for non-blocking SQLite
- Session per request via FastAPI yield dependency
- expire_on_commit=False prevents implicit I/O after commit in async context
- Engine created once, session factory reused
"""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config.settings import get_settings

_settings = get_settings()

# Create async engine
engine = create_async_engine(
    _settings.database_url,
    echo=_settings.debug,
    future=True,
)

# Session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db_session() -> AsyncSession:
    """
    Yield a database session for FastAPI dependency injection.

    Yields:
        AsyncSession: Database session
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
