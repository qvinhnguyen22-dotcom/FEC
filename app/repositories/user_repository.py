# -*- coding: utf-8 -*-
"""
User Repository for Authentication and RBAC lookups.
"""

from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.schema import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Repository handling User entity database operations."""

    def __init__(self, db: Session):
        super().__init__(User, db)

    def get_by_username(self, username: str) -> Optional[User]:
        """Lookup user by unique username."""
        stmt = select(User).where(User.username == username)
        return self.db.scalars(stmt).first()

    def get_by_email(self, email: str) -> Optional[User]:
        """Lookup user by unique email."""
        stmt = select(User).where(User.email == email)
        return self.db.scalars(stmt).first()
