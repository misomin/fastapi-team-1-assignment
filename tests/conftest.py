from collections.abc import AsyncIterator
import os

import httpx
import pytest_asyncio
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

# Ensure application settings are loaded from .env.test before importing the app.
os.environ.setdefault("ENV", "test")

from wapang.app.users.models import User
from wapang.database.common import Base
from wapang.database.connection import get_db_session
from wapang.main import app


@pytest_asyncio.fixture
async def db_engine() -> AsyncIterator[AsyncEngine]:
    test_engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    try:
        yield test_engine
    finally:
        async with test_engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await test_engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    session_factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    async def override_get_db_session() -> AsyncIterator[AsyncSession]:
        try:
            yield db_session
            await db_session.commit()
        except Exception:
            await db_session.rollback()
            raise

    app.dependency_overrides[get_db_session] = override_get_db_session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
        follow_redirects=True,
    ) as test_client:
        try:
            yield test_client
        finally:
            app.dependency_overrides.pop(get_db_session, None)


@pytest_asyncio.fixture
async def user(client: httpx.AsyncClient) -> User:
    response = await client.post(
        "/api/users",
        json={"email": "test1234@snu.ac.kr", "password": "password123"},
    )
    response_data = response.json()

    return User(
        id=response_data["id"],
        email=response_data["email"],
        nickname=response_data.get("nickname"),
        address=response_data.get("address"),
        phone_number=response_data.get("phone_number"),
    )


@pytest_asyncio.fixture
async def token(client: httpx.AsyncClient, user: User) -> dict[str, str]:
    response = await client.post(
        "/api/auth/tokens",
        json={"email": "test1234@snu.ac.kr", "password": "password123"},
    )
    response_data = response.json()
    return {
        "access_token": response_data["access_token"],
        "refresh_token": response_data["refresh_token"],
    }


@pytest_asyncio.fixture
async def access_token(token: dict[str, str]) -> str:
    return token["access_token"]
