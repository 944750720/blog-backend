from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel import text
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings


class DatabaseManager:
    """Manages AsyncEngine lifecycle; init/close are called from the FastAPI lifespan."""

    def __init__(self) -> None:
        self._engine: AsyncEngine | None = None
        self._sessionmaker: async_sessionmaker[AsyncSession] | None = None

    @property
    def engine(self) -> AsyncEngine:
        if self._engine is None:
            raise RuntimeError("DatabaseManager is not initialized; call init() first")
        return self._engine

    def init(self) -> None:
        self._engine = create_async_engine(
            settings.database.DB_URL,
            echo=settings.database.DB_ECHO,
            pool_size=settings.database.DB_POOL_SIZE,
            max_overflow=settings.database.DB_MAX_OVERFLOW,
            pool_pre_ping=True,
        )
        self._sessionmaker = async_sessionmaker(
            self._engine, class_=AsyncSession, expire_on_commit=False
        )

    async def close(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._sessionmaker = None

    async def ping(self) -> bool:
        async with self.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    def session(self) -> AsyncSession:
        if self._sessionmaker is None:
            raise RuntimeError("DatabaseManager is not initialized; call init() first")
        return self._sessionmaker()


db_manager = DatabaseManager()


async def get_session() -> AsyncGenerator[AsyncSession]:
    """Session dependency for FastAPI Depends."""
    async with db_manager.session() as session:
        yield session
