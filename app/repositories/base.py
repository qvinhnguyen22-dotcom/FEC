# -*- coding: utf-8 -*-
"""
Generic Base Repository using SQLAlchemy 2.0 syntax.
Provides standard CRUD methods for domain entities.
"""

from typing import TypeVar, Generic, Type, Optional, List, Any, Dict
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from app.core.database import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """Generic repository implementing standard CRUD operations."""

    def __init__(self, model: Type[ModelType], db: Session):
        self.model = model
        self.db = db

    def get_by_id(self, id: Any) -> Optional[ModelType]:
        """Fetch a single record by its primary key ID."""
        return self.db.get(self.model, id)

    def list_all(self, skip: int = 0, limit: int = 100) -> List[ModelType]:
        """Retrieve paginated list of records."""
        stmt = select(self.model).offset(skip).limit(limit)
        return list(self.db.scalars(stmt).all())

    def count(self) -> int:
        """Count total records in the table."""
        stmt = select(func.count()).select_from(self.model)
        return self.db.scalar(stmt) or 0

    def create(self, entity: ModelType) -> ModelType:
        """Persist a new entity to the database."""
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def update(self, entity: ModelType, update_data: Dict[str, Any]) -> ModelType:
        """Update fields of an existing entity."""
        for field, value in update_data.items():
            if hasattr(entity, field):
                setattr(entity, field, value)
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def delete(self, id: Any) -> bool:
        """Delete an entity by its primary key ID."""
        entity = self.get_by_id(id)
        if entity:
            self.db.delete(entity)
            self.db.commit()
            return True
        return False
