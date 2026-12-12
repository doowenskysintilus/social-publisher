from __future__ import annotations

from sqlalchemy import func, select

from app.extensions import db
from app.models import User


class UserRepository:
    def get(self, user_id: str, *, include_deleted: bool = False) -> User | None:
        query = select(User).where(User.id == user_id)
        if not include_deleted:
            query = query.where(User.deleted_at.is_(None))
        return db.session.scalar(query)

    def by_email(self, email: str, *, include_deleted: bool = False) -> User | None:
        query = select(User).where(func.lower(User.email) == email.casefold())
        if not include_deleted:
            query = query.where(User.deleted_at.is_(None))
        return db.session.scalar(query)

    def add(self, user: User) -> None:
        db.session.add(user)
