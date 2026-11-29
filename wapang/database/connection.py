from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from wapang.database.settings import DB_SETTINGS


class DatabaseManager:
    def __init__(self):
        self.engine = create_async_engine(
            DB_SETTINGS.async_url,
            pool_recycle=28000,
            pool_size=10,
            pool_pre_ping=True,
        )
        self.session_factory = async_sessionmaker(
            bind=self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

database_manager = DatabaseManager()

async def get_db_session() -> AsyncIterator[AsyncSession]:
    async with database_manager.session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
