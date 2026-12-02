from unittest.mock import AsyncMock, Mock

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from uuid import UUID

import pytest

from wapang.app.users.models import User
from wapang.database import connection


async def test_user_ids_are_distinct_uuid7(db_session):
    users = [User(email=f"user{i}@example.com", hashed_password="test-hash") for i in range(2)]
    db_session.add_all(users)
    await db_session.flush()
    assert users[0].id != users[1].id
    assert all(UUID(user.id).version == 7 for user in users)


@pytest.mark.parametrize("body", [
    {"email": "invalid", "password": "password123"},
    {"email": "user@example.com", "password": 123},
    {"email": None, "password": "password123"},
])
async def test_invalid_input_uses_assignment_error(client, body):
    response = await client.post("/api/users", json=body)
    assert response.status_code == 400
    assert response.json() == {"error_code": "ERR_003", "error_msg": "INVALID FIELD FORMAT"}


async def test_invalid_json_uses_assignment_error(client):
    response = await client.post("/api/users", content="{", headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert response.json() == {"error_code": "ERR_003", "error_msg": "INVALID FIELD FORMAT"}


@pytest.mark.parametrize("outcome", ["success", "request_error", "commit_error"])
async def test_db_requests_reuse_factory_and_manage_transactions(
    monkeypatch, db_engine, outcome
):
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
    session = session_factory()
    factory = Mock(return_value=session)
    commit = AsyncMock(wraps=session.commit)
    rollback = AsyncMock(wraps=session.rollback)
    close = AsyncMock(wraps=session.close)
    monkeypatch.setattr(session, "commit", commit)
    monkeypatch.setattr(session, "rollback", rollback)
    monkeypatch.setattr(session, "close", close)
    monkeypatch.setattr(connection.database_manager, "session_factory", factory)
    create_engine = Mock(side_effect=AssertionError("Request must reuse the existing engine"))
    monkeypatch.setattr(connection, "create_async_engine", create_engine)

    request = connection.get_db_session()
    assert await anext(request) is session
    session.add(User(email="transaction@example.com", hashed_password="test-hash"))
    # Persist within the transaction so the failure paths must actually roll back.
    await session.flush()

    if outcome == "success":
        with pytest.raises(StopAsyncIteration):
            await anext(request)
        commit.assert_awaited_once()
        rollback.assert_not_awaited()
    elif outcome == "request_error":
        error = ValueError("request failed")
        with pytest.raises(ValueError) as raised:
            await request.athrow(error)
        assert raised.value is error
        commit.assert_not_awaited()
        rollback.assert_awaited_once()
    else:
        error = RuntimeError("commit failed")
        commit.side_effect = error
        with pytest.raises(RuntimeError) as raised:
            await anext(request)
        assert raised.value is error
        commit.assert_awaited_once()
        rollback.assert_awaited_once()

    close.assert_awaited_once()
    factory.assert_called_once_with()
    create_engine.assert_not_called()

    # A new session sees committed rows only; failed requests leave no data behind.
    async with session_factory() as verification_session:
        saved = await verification_session.scalar(
            select(User).where(User.email == "transaction@example.com")
        )
        assert (saved is not None) == (outcome == "success")
