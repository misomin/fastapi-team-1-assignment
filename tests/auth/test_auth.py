from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from wapang.app.auth import utils
from wapang.app.auth.exceptions import InvalidTokenException
from wapang.app.auth.repositories import AuthRepository


def test_tokens_are_unique_in_same_second(monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls):
            return cls(2026, 1, 1)

    monkeypatch.setattr(utils, "datetime", FixedDatetime)
    assert utils.issue_token("user-id", 15, "test-secret") != utils.issue_token("user-id", 15, "test-secret")


async def test_refresh_rotates_tokens_and_rejects_reuse(client, token):
    headers = {"Authorization": f"Bearer {token['refresh_token']}"}
    response = await client.get("/api/auth/tokens/refresh", headers=headers)
    assert response.status_code == 200
    rotated = response.json()
    assert rotated["refresh_token"] != token["refresh_token"]
    assert rotated["access_token"] != token["access_token"]
    rejected = await client.get("/api/auth/tokens/refresh", headers=headers)
    assert rejected.status_code == 401
    assert rejected.json() == {"error_code": "ERR_007", "error_msg": "INVALID TOKEN"}
    response = await client.get("/api/auth/tokens/refresh", headers={"Authorization": f"Bearer {rotated['refresh_token']}"})
    assert response.status_code == 200


@pytest.mark.parametrize("operation", ["refresh", "delete"])
async def test_logged_out_refresh_token_is_rejected(client, token, operation):
    headers = {"Authorization": f"Bearer {token['refresh_token']}"}
    response = await client.delete("/api/auth/tokens", headers=headers)
    assert response.status_code == 204
    assert response.content == b""
    if operation == "refresh":
        response = await client.get("/api/auth/tokens/refresh", headers=headers)
    else:
        response = await client.delete("/api/auth/tokens", headers=headers)
    assert response.status_code == 401
    assert response.json() == {"error_code": "ERR_007", "error_msg": "INVALID TOKEN"}


async def test_blocked_token_insert_race_is_auth_error(db_session, monkeypatch):
    repository = AuthRepository(db_session)
    expires = datetime(2030, 1, 1)
    await repository.block_refresh_token("same-token", expires)
    await db_session.commit()
    # 다른 요청이 사전 조회 직후 토큰을 폐기한 상황을 재현합니다.
    monkeypatch.setattr(db_session, "get", AsyncMock(return_value=None))
    with pytest.raises(InvalidTokenException):
        await repository.block_refresh_token("same-token", expires)
    await db_session.rollback()


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/auth/tokens/refresh"),
    ("DELETE", "/api/auth/tokens"),
])
@pytest.mark.parametrize("headers,status,code", [
    ({}, 401, "ERR_005"),
    ({"Authorization": "invalid"}, 400, "ERR_006"),
    ({"Authorization": "Bearer invalidtoken"}, 401, "ERR_007"),
])
async def test_token_operations_reject_invalid_authorization(
    client, method, path, headers, status, code
):
    response = await client.request(method, path, headers=headers)
    assert response.status_code == status
    assert response.json()["error_code"] == code


@pytest.mark.parametrize("email,password", [
    ("unknown@example.com", "password123"),
    ("test1234@snu.ac.kr", "wrongpassword"),
])
async def test_signin_rejects_invalid_credentials(client, user, email, password):
    response = await client.post(
        "/api/auth/tokens", json={"email": email, "password": password}
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "ERR_001"
