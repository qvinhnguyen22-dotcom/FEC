# -*- coding: utf-8 -*-
"""
Authentication and User Profile Endpoints.
Provides login, current user introspection, and RBAC authorization verification.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.schemas.common import UnifiedResponse, ProvenanceLabel
from app.schemas.auth import LoginRequest, RegisterAccountRequest, TokenResponse, UserResponse, UserRole
from app.models.schema import User
from app.services.auth_service import AuthService
from app.api.dependencies import get_current_user, require_role

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=UnifiedResponse[TokenResponse])
def login(login_req: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate credentials (Email or Username) and issue JWT bearer token."""
    auth_service = AuthService(db)
    user, access_token = auth_service.authenticate_user(
        username=login_req.username,
        password=login_req.password
    )

    user_resp = UserResponse.model_validate(user)
    token_resp = TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=user_resp
    )

    return UnifiedResponse(
        status="success",
        data=token_resp,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.post("/register", response_model=UnifiedResponse[TokenResponse], status_code=status.HTTP_201_CREATED)
def register_account(reg_req: RegisterAccountRequest, db: Session = Depends(get_db)):
    """Register a new Enterprise/Factory account or Rescue Partner account and issue JWT token."""
    auth_service = AuthService(db)
    user, access_token = auth_service.register_account(reg_req)
    user_resp = UserResponse.model_validate(user)
    token_resp = TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=user_resp,
    )
    return UnifiedResponse(
        status="success",
        data=token_resp,
        message=f"Đăng ký thành công tài khoản {user.email}!",
        provenance=ProvenanceLabel.OBSERVED,
    )


@router.get("/me", response_model=UnifiedResponse[UserResponse])
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    """Return identity and roles of currently authenticated user."""
    user_resp = UserResponse.model_validate(current_user)
    return UnifiedResponse(
        status="success",
        data=user_resp,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/rbac-test/admin", response_model=UnifiedResponse[dict])
def test_admin_role_access(current_user: User = Depends(require_role(UserRole.ADMIN))):
    """Test endpoint restricted to ROLE_ADMIN only."""
    return UnifiedResponse(
        status="success",
        data={
            "message": "Chào mừng Quản trị viên hệ thống FEC.",
            "user": current_user.username,
            "role": current_user.role
        },
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/rbac-test/dispatcher", response_model=UnifiedResponse[dict])
def test_dispatcher_role_access(
    current_user: User = Depends(require_role(UserRole.DISPATCHER, UserRole.ADMIN))
):
    """Test endpoint accessible by ROLE_DISPATCHER and ROLE_ADMIN."""
    return UnifiedResponse(
        status="success",
        data={
            "message": "Khu vực điều vận đội xe và định tuyến giao hàng.",
            "user": current_user.username,
            "role": current_user.role
        },
        provenance=ProvenanceLabel.OBSERVED
    )
