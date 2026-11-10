# -*- coding: utf-8 -*-
"""
Authentication & Authorization Pydantic Schemas.
"""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class UserRole(str, Enum):
    CFO = "ROLE_CFO"
    DISPATCHER = "ROLE_DISPATCHER"
    WH_MGR = "ROLE_WH_MGR"
    EMERGENCY = "ROLE_EMERGENCY"
    ADMIN = "ROLE_ADMIN"


class LoginRequest(BaseModel):
    username: str = Field(..., json_schema_extra={"example": "dispatcher_q7"})
    password: str = Field(..., json_schema_extra={"example": "Dispatcher@2026"})


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse
