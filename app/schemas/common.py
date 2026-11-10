# -*- coding: utf-8 -*-
"""
Common Pydantic Schemas: Unified Response Envelope, Pagination & Provenance.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Generic, TypeVar, Optional, List, Any
from pydantic import BaseModel, Field

T = TypeVar("T")


class ProvenanceLabel(str, Enum):
    OBSERVED = "[OBSERVED]"
    DERIVED = "[DERIVED]"
    FORECAST = "[FORECAST]"
    SYNTHETIC = "[SYNTHETIC]"
    ASSUMPTION = "[ASSUMPTION]"
    USER_OVERRIDE = "[USER_OVERRIDE]"


class UnifiedResponse(BaseModel, Generic[T]):
    """Standard success response envelope for all FEC APIs."""
    status: str = "success"
    data: T
    provenance: ProvenanceLabel = ProvenanceLabel.DERIVED
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class PaginationParams(BaseModel):
    """Query parameters for paginated endpoints."""
    page: int = Field(default=1, ge=1, description="Page number starting at 1")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PaginatedData(BaseModel, Generic[T]):
    items: List[T]
    total_items: int
    current_page: int
    total_pages: int
    page_size: int


class PaginatedResponse(UnifiedResponse[PaginatedData[T]], Generic[T]):
    pass
