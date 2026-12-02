from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from wapang.app.users.models import User
from wapang.database.connection import get_db_session

class UserRepository:
    def __init__(self, session: Annotated[AsyncSession, Depends(get_db_session)]) -> None:
        self.session = session

    async def create_user(self, email: str, hashed_password: str) -> User:
        user = User(email=email, hashed_password=hashed_password)
        self.session.add(user)

        await self.session.flush()
        
        return user

    async def get_user_by_id(self, user_id: str) -> User | None:
        return await self.session.scalar(select(User).where(User.id == user_id))
    
    async def get_user_by_email(self, email: str) -> User | None:
        return await self.session.scalar(select(User).where(User.email == email))

    async def update_user(self, user: User, updates: dict[str, str]) -> User:
        for field_name, value in updates.items():
            setattr(user, field_name, value)

        await self.session.flush()
        return user

    async def get_orders_by_user_id(self, user_id: str) -> list:
        from wapang.app.orders.models import Order

        statement = select(Order).where(Order.user_id == user_id)
        result = await self.session.scalars(statement)
        return list(result.all())
