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
    ENTERPRISE = "ROLE_ENTERPRISE"
    ADMIN = "ROLE_ADMIN"


class LoginRequest(BaseModel):
    username: str = Field(..., description="Email hoặc tên đăng nhập", json_schema_extra={"example": "nidec@fec-enterprise.vn"})
    password: str = Field(..., json_schema_extra={"example": "Nidec@2026"})


class RegisterAccountRequest(BaseModel):
    account_type: str = Field(default="ENTERPRISE", description="ENTERPRISE hoặc RESCUE")
    email: str = Field(..., min_length=5, max_length=128)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=128)
    phone_number: str = Field(default="0909000111", max_length=32)
    # Enterprise-specific fields
    company_name: Optional[str] = Field(default=None, max_length=160)
    business_type: str = Field(default="FACTORY", max_length=32)
    tax_code: str = Field(default="0318889999", max_length=32)
    subscription_tier: str = Field(default="ENT_PRO", max_length=24)
    dataset_version_id: Optional[str] = None
    # Rescue-specific fields
    station_name: Optional[str] = Field(default=None, max_length=128)
    lat: float = Field(default=10.7425)
    lng: float = Field(default=106.7235)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    email: str
    full_name: str
    role: str
    tenant_id: Optional[str] = None
    station_name: Optional[str] = None
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse
