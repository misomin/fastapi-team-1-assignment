from typing import Annotated
from fastapi import Depends
from wapang.app.items.models import Item
from wapang.app.items.repositories import ItemRepository
from wapang.app.items.exceptions import (
    ItemNotFoundException,
    NoStoreOwnedException,
    NotYourItemException,
    StoreNotFoundException,
)
from wapang.common.exceptions import MissingRequiredFieldException

class ItemService:
    def __init__(
        self,
        item_repository: Annotated[ItemRepository, Depends()],
    ) -> None:
        self.item_repository = item_repository

    async def create_item(
        self, user_id: str, name: str, price: int, stock: int
    ) -> Item:
        store = await self.item_repository.get_store_by_user_id(user_id)
        if store is None:
            raise NoStoreOwnedException()

        return await self.item_repository.create_item(
            store.id, name, price, stock
        )

    async def update_item(
        self, user_id: str, item_id: str, changes: dict
    ) -> Item:
        store = await self.item_repository.get_store_by_user_id(user_id)
        if store is None:
            raise NoStoreOwnedException()

        item = await self.item_repository.get_item_by_id(item_id)
        if item is None:
            raise ItemNotFoundException()
        if item.store_id != store.id:
            raise NotYourItemException()
        if not changes:
            raise MissingRequiredFieldException()

        if "item_name" in changes:
            changes["name"] = changes.pop("item_name")

        return await self.item_repository.update_item(item, changes)

    async def list_items(
        self,
        store_id: str | None = None,
        min_price: int | None = None,
        max_price: int | None = None,
        in_stock: bool = False,
    ) -> list[Item]:
        if (
            store_id is not None
            and await self.item_repository.get_store_by_id(store_id) is None
        ):
            raise StoreNotFoundException()

        return await self.item_repository.list_items(
            store_id, min_price, max_price, in_stock
        )

    async def delete_item(self, user_id: str, item_id: str) -> None:
        item = await self.item_repository.get_item_by_id(item_id)
        if item is None:
            raise ItemNotFoundException()

        store = await self.item_repository.get_store_by_user_id(user_id)
        if store is None or item.store_id != store.id:
            raise NotYourItemException()

        await self.item_repository.delete_item(item)
