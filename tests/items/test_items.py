import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from wapang.app.items.models import Item
from wapang.app.stores.models import Store
from wapang.app.users.models import User


@pytest_asyncio.fixture
async def store(db_session: AsyncSession, user: User) -> Store:
    store = Store(
        user_id=user.id,
        name="Waffle Store",
        address="Seoul",
        email="store@example.com",
        phone_number="010-1234-5678",
        delivery_fee=3000,
    )
    db_session.add(store)
    await db_session.commit()
    return store

@pytest_asyncio.fixture
async def item(db_session: AsyncSession, store: Store) -> Item:
    item = Item(store_id=store.id, name="Waffle", price=10000, stock=5)
    db_session.add(item)
    await db_session.commit()
    return item

async def test_create_item(
    client: AsyncClient,
    db_session: AsyncSession,
    store: Store,
    access_token: str,
):
    response = await client.post(
        "/api/items",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"item_name": "Syrup", "price": 3000, "stock": 8},
    )

    assert response.status_code == 201
    assert response.json()["item_name"] == "Syrup"

    saved_item = await db_session.get(Item, response.json()["id"])
    assert saved_item is not None
    assert saved_item.store_id == store.id

async def test_list_items(client: AsyncClient, item: Item):
    response = await client.get("/api/items", params={"in_stock": "true"})

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": item.id,
            "item_name": "Waffle",
            "price": 10000,
            "stock": 5,
            "store_id": item.store_id,
            "store_name": "Waffle Store",
        }
    ]

async def test_update_item(
    client: AsyncClient, item: Item, access_token: str
):
    response = await client.patch(
        f"/api/items/{item.id}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"price": 12000},
    )

    assert response.status_code == 200
    assert response.json()["price"] == 12000
    assert response.json()["item_name"] == "Waffle"

async def test_delete_item(
    client: AsyncClient,
    db_session: AsyncSession,
    item: Item,
    access_token: str,
):
    response = await client.delete(
        f"/api/items/{item.id}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 204
    assert await db_session.get(Item, item.id) is None

@pytest.mark.parametrize(
    ("body", "error_code"),
    [
        ({"price": 1000, "stock": 1}, "ERR_002"),
        ({"item_name": "A", "price": 1000, "stock": 1}, "ERR_003"),
        ({"item_name": "Valid", "price": -1, "stock": 1}, "ERR_003"),
        ({"item_name": "Valid", "price": 1000, "stock": -1}, "ERR_003"),
        ({"item_name": "Valid", "price": "1000", "stock": 1}, "ERR_003"),
    ],
)
async def test_create_item_invalid_body(
    client: AsyncClient, store: Store, access_token: str,
    body: dict, error_code: str
):
    response = await client.post(
        "/api/items",
        headers={"Authorization": f"Bearer {access_token}"},
        json=body,
    )
    assert response.status_code == 400
    assert response.json()["error_code"] == error_code

async def test_create_item_without_store(
    client: AsyncClient, access_token: str
):
    response = await client.post(
        "/api/items",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"item_name": "Waffle", "price": 10000, "stock": 5},
    )
    assert response.status_code == 403
    assert response.json()["error_code"] == "ERR_011"

async def test_update_item_empty(
    client: AsyncClient, item: Item, access_token: str
):
    response = await client.patch(
        f"/api/items/{item.id}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={},
    )
    assert response.status_code == 400
    assert response.json()["error_code"] == "ERR_002"

async def test_update_item_not_found(
    client: AsyncClient, store: Store, access_token: str
):
    response = await client.patch(
        "/api/items/missing-item",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"price": 12000},
    )
    assert response.status_code == 404
    assert response.json()["error_code"] == "ERR_013"

async def test_delete_item_not_found(client: AsyncClient, access_token: str):
    response = await client.delete(
        "/api/items/missing-item",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert response.status_code == 404
    assert response.json()["error_code"] == "ERR_013"

async def test_list_items_filters(
    client: AsyncClient, db_session: AsyncSession, item: Item
):
    db_session.add_all([
        Item(store_id=item.store_id, name="Cheap", price=2000, stock=0),
        Item(store_id=item.store_id, name="Expensive", price=20000, stock=3),
    ])
    await db_session.commit()

    response = await client.get(
        "/api/items",
        params={
            "store_id": item.store_id,
            "min_price": 9000,
            "max_price": 11000,
            "in_stock": "true",
        },
    )

    assert response.status_code == 200
    assert [entry["id"] for entry in response.json()] == [item.id]

async def test_list_items_unknown_store(client: AsyncClient):
    response = await client.get(
        "/api/items", params={"store_id": "missing-store"}
    )
    assert response.status_code == 404
    assert response.json()["error_code"] == "ERR_010"

@pytest_asyncio.fixture
async def other_item(db_session: AsyncSession) -> Item:
    other_user = User(
        email="other@example.com",
        hashed_password="unused-for-this-test",
    )
    db_session.add(other_user)
    await db_session.flush()

    other_store = Store(
        user_id=other_user.id,
        name="Other Store",
        address="Busan",
        email="other-store@example.com",
        phone_number="010-9999-8888",
        delivery_fee=2000,
    )
    db_session.add(other_store)
    await db_session.flush()

    product = Item(
        store_id=other_store.id,
        name="Other Product",
        price=5000,
        stock=4,
    )
    db_session.add(product)
    await db_session.commit()
    return product

async def test_update_other_stores_item(
    client: AsyncClient, store: Store, other_item: Item, access_token: str
):
    response = await client.patch(
        f"/api/items/{other_item.id}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"price": 6000},
    )
    assert response.status_code == 403
    assert response.json()["error_code"] == "ERR_014"

async def test_delete_other_stores_item(
    client: AsyncClient, store: Store, other_item: Item, access_token: str
):
    response = await client.delete(
        f"/api/items/{other_item.id}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert response.status_code == 403
    assert response.json()["error_code"] == "ERR_014"

async def test_update_item_without_store(
    client: AsyncClient, access_token: str
):
    response = await client.patch(
        "/api/items/any-item",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"price": 6000},
    )
    assert response.status_code == 403
    assert response.json()["error_code"] == "ERR_011"

@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        (
            "POST",
            "/api/items",
            {"item_name": "Waffle", "price": 1000, "stock": 1},
        ),
        ("PATCH", "/api/items/any-item", {"price": 1000}),
        ("DELETE", "/api/items/any-item", None),
    ],
)

@pytest.mark.parametrize(
    ("authorization", "status_code", "error_code"),
    [
        (None, 401, "ERR_005"),
        ("bad-header", 400, "ERR_006"),
        ("Bearer invalidtoken", 401, "ERR_007"),
    ],
)

async def test_item_write_requires_valid_token(
    client: AsyncClient,
    method: str,
    path: str,
    body: dict | None,
    authorization: str | None,
    status_code: int,
    error_code: str,
):
    headers = (
        {"Authorization": authorization}
        if authorization is not None
        else {}
    )
    response = await client.request(
        method, path, headers=headers, json=body
    )

    assert response.status_code == status_code
    assert response.json()["error_code"] == error_code

@pytest.mark.parametrize(
    "body",
    [
        {"item_name": "A"},
        {"price": -1},
        {"stock": -1},
        {"price": "1000"},
        {"stock": None},
    ],
)
async def test_update_item_invalid_fields(
    client: AsyncClient, item: Item, access_token: str, body: dict
):
    response = await client.patch(
        f"/api/items/{item.id}",
        headers={"Authorization": f"Bearer {access_token}"},
        json=body,
    )
    assert response.status_code == 400
    assert response.json()["error_code"] == "ERR_003"


async def test_update_item_name(
    client: AsyncClient, db_session: AsyncSession, item: Item, access_token: str
):
    response = await client.patch(
        f"/api/items/{item.id}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"item_name": "New Waffle"},
    )

    assert response.status_code == 200
    assert response.json()["item_name"] == "New Waffle"
    saved_item = await db_session.get(Item, item.id)
    assert saved_item.name == "New Waffle"
