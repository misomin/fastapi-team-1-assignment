import pytest
import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from wapang.app.items.models import Item


STORE_BODY = {
    "store_name": "와플상점",
    "address": "서울시 관악구",
    "email": "store@example.com",
    "phone_number": "010-1234-5678",
    "delivery_fee": 3000,
}


def auth(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


async def create_store(client: httpx.AsyncClient, access_token: str, **changes):
    return await client.post(
        "/api/stores",
        headers=auth(access_token),
        json={**STORE_BODY, **changes},
    )


async def another_user_token(client: httpx.AsyncClient) -> str:
    credentials = {
        "email": "other@example.com",
        "password": "password123",
    }
    assert (await client.post("/api/users", json=credentials)).status_code == 201
    response = await client.post("/api/auth/tokens", json=credentials)
    assert response.status_code == 200
    return response.json()["access_token"]


def assert_error(response, status_code: int, code: str, message: str):
    assert response.status_code == status_code
    assert response.json() == {
        "error_code": code,
        "error_msg": message,
    }


async def test_create_and_get_store(client: httpx.AsyncClient, access_token: str):
    created = await create_store(client, access_token)

    assert created.status_code == 201
    store_id = created.json()["id"]
    assert created.json() == {"id": store_id, **STORE_BODY}

    fetched = await client.get(f"/api/stores/{store_id}")
    assert fetched.status_code == 200
    assert fetched.json() == created.json()


async def test_create_store_requires_authentication(client: httpx.AsyncClient):
    assert_error(
        await client.post("/api/stores", json=STORE_BODY),
        401, "ERR_005", "UNAUTHENTICATED",
    )
    assert_error(
        await client.post(
            "/api/stores",
            headers={"Authorization": "invalid"},
            json=STORE_BODY,
        ),
        400, "ERR_006", "BAD AUTHORIZATION HEADER",
    )
    assert_error(
        await client.post(
            "/api/stores",
            headers=auth("invalid"),
            json=STORE_BODY,
        ),
        401, "ERR_007", "INVALID TOKEN",
    )


async def test_create_store_rejects_missing_field(
    client: httpx.AsyncClient, access_token: str
):
    body = {key: value for key, value in STORE_BODY.items() if key != "store_name"}
    assert_error(
        await client.post("/api/stores", headers=auth(access_token), json=body),
        400, "ERR_002", "MISSING REQUIRED FIELDS",
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"store_name": "가나"},
        {"store_name": "가" * 21},
        {"address": "가" * 101},
        {"email": "invalid"},
        {"phone_number": "010-123-5678"},
        {"delivery_fee": -1},
        {"delivery_fee": True},
    ],
)
async def test_create_store_rejects_invalid_fields(
    client: httpx.AsyncClient, access_token: str, changes: dict
):
    assert_error(
        await create_store(client, access_token, **changes),
        400, "ERR_003", "INVALID FIELD FORMAT",
    )


async def test_create_store_rejects_second_store(
    client: httpx.AsyncClient, access_token: str
):
    assert (await create_store(client, access_token)).status_code == 201

    assert_error(
        await create_store(
            client,
            access_token,
            store_name="다른상점",
            email="other-store@example.com",
            phone_number="010-9876-5432",
        ),
        409, "ERR_008", "STORE ALREADY EXISTS",
    )


@pytest.mark.parametrize("field", ["store_name", "email", "phone_number"])
async def test_create_store_rejects_duplicate_info(
    client: httpx.AsyncClient, access_token: str, field: str
):
    assert (await create_store(client, access_token)).status_code == 201
    other_token = await another_user_token(client)

    other_values = {
        "store_name": "다른상점",
        "email": "other-store@example.com",
        "phone_number": "010-9876-5432",
        field: STORE_BODY[field],
    }
    assert_error(
        await create_store(client, other_token, **other_values),
        409, "ERR_009", "STORE INFO CONFLICT",
    )


async def test_update_store(client: httpx.AsyncClient, access_token: str):
    store_id = (await create_store(client, access_token)).json()["id"]

    response = await client.patch(
        f"/api/stores/{store_id}",
        headers=auth(access_token),
        json={"store_name": "새와플상점", "delivery_fee": 5000},
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": store_id,
        **STORE_BODY,
        "store_name": "새와플상점",
        "delivery_fee": 5000,
    }
    assert (await client.get(f"/api/stores/{store_id}")).json() == response.json()


async def test_update_store_requires_a_field(
    client: httpx.AsyncClient, access_token: str
):
    store_id = (await create_store(client, access_token)).json()["id"]

    assert_error(
        await client.patch(
            f"/api/stores/{store_id}",
            headers=auth(access_token),
            json={},
        ),
        400, "ERR_002", "MISSING REQUIRED FIELDS",
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"store_name": None},
        {"store_name": "가나"},
        {"address": None},
        {"address": "가" * 101},
        {"email": None},
        {"email": "invalid"},
        {"phone_number": None},
        {"phone_number": "123"},
        {"delivery_fee": None},
        {"delivery_fee": -1},
        {"delivery_fee": True},
    ],
)
async def test_update_store_rejects_invalid_fields(
    client: httpx.AsyncClient, access_token: str, changes: dict
):
    store_id = (await create_store(client, access_token)).json()["id"]

    assert_error(
        await client.patch(
            f"/api/stores/{store_id}",
            headers=auth(access_token),
            json=changes,
        ),
        400, "ERR_003", "INVALID FIELD FORMAT",
    )


@pytest.mark.parametrize("field", ["store_name", "email", "phone_number"])
async def test_update_store_rejects_duplicate_info(
    client: httpx.AsyncClient, access_token: str, field: str
):
    assert (await create_store(client, access_token)).status_code == 201
    other_token = await another_user_token(client)

    other_store = await create_store(
        client,
        other_token,
        store_name="다른상점",
        email="other-store@example.com",
        phone_number="010-9876-5432",
    )
    other_id = other_store.json()["id"]

    assert_error(
        await client.patch(
            f"/api/stores/{other_id}",
            headers=auth(other_token),
            json={field: STORE_BODY[field]},
        ),
        409, "ERR_009", "STORE INFO CONFLICT",
    )


async def test_update_store_checks_ownership(
    client: httpx.AsyncClient, access_token: str
):
    store_id = (await create_store(client, access_token)).json()["id"]
    other_token = await another_user_token(client)

    assert_error(
        await client.patch(
            f"/api/stores/{store_id}",
            headers=auth(other_token),
            json={"delivery_fee": 1},
        ),
        403, "ERR_011", "NO STORE OWNED",
    )

    other_store = await create_store(
        client,
        other_token,
        store_name="다른상점",
        email="other-store@example.com",
        phone_number="010-9876-5432",
    )
    other_id = other_store.json()["id"]

    assert_error(
        await client.patch(
            f"/api/stores/{other_id}",
            headers=auth(access_token),
            json={"delivery_fee": 1},
        ),
        403, "ERR_012", "NOT YOUR STORE",
    )

    assert_error(
        await client.patch(
            "/api/stores/missing",
            headers=auth(access_token),
            json={"delivery_fee": 1},
        ),
        404, "ERR_010", "STORE NOT FOUND",
    )


async def test_get_store_and_items_not_found(client: httpx.AsyncClient):
    assert_error(
        await client.get("/api/stores/missing"),
        404, "ERR_010", "STORE NOT FOUND",
    )
    assert_error(
        await client.get("/api/stores/missing/items"),
        404, "ERR_010", "STORE NOT FOUND",
    )


async def test_list_store_items(
    client: httpx.AsyncClient, db_session: AsyncSession, access_token: str
):
    store_id = (await create_store(client, access_token)).json()["id"]
    assert (await client.get(f"/api/stores/{store_id}/items")).json() == []

    first = Item(store_id=store_id, name="와플", price=10000, stock=15)
    second = Item(store_id=store_id, name="시럽", price=3000, stock=8)
    db_session.add_all([first, second])
    await db_session.commit()

    response = await client.get(f"/api/stores/{store_id}/items")
    assert response.status_code == 200
    assert response.json() == [
        {"id": first.id, "item_name": "와플", "price": 10000, "stock": 15},
        {"id": second.id, "item_name": "시럽", "price": 3000, "stock": 8},
    ]
