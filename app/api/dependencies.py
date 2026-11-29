# -*- coding: utf-8 -*-
"""
FastAPI Dependencies for Database Sessions, Authentication, and RBAC Authorization.
"""

from typing import List, Callable, Optional
from fastapi import Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import decode_access_token
from app.core.exceptions import UnauthorizedException, ForbiddenException
from app.models.schema import User
from app.services.auth_service import AuthService
from app.schemas.auth import UserRole

security_scheme = HTTPBearer(auto_error=False)


def get_optional_current_user(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Return authenticated User when Bearer token is provided; otherwise None."""
    if not auth or not auth.credentials:
        return None
    payload = decode_access_token(auth.credentials)
    if not payload or not payload.get("sub"):
        raise UnauthorizedException("Mã xác thực Bearer Token không hợp lệ hoặc đã hết hạn.")
    return AuthService(db).get_user_by_id(payload["sub"])


def enforce_tenant_access(tenant_id: str, current_user: Optional[User]) -> None:
    """
    Server-side multi-tenant data isolation:
    - ROLE_ENTERPRISE accounts may ONLY access their own `tenant_id`.
    - Command Center / Rescue / Admin roles may inspect all tenants for coordination.
    """
    if current_user is None:
        return
    if current_user.role == UserRole.ENTERPRISE.value:
        if not current_user.tenant_id or current_user.tenant_id != tenant_id:
            raise ForbiddenException(
                "Quyền truy cập bị từ chối: Tài khoản Doanh nghiệp chỉ được phép xem và thao tác dữ liệu của chính đơn vị mình!"
            )


def enforce_command_center_access(current_user: Optional[User]) -> None:
    """
    Prevent ROLE_ENTERPRISE accounts from invoking Command Center-only operations
    (approving/resolving exceptions, triggering AI exception dispatch, reading macro all-enterprise reports,
    or modifying CRM thread status).
    """
    if current_user is None:
        return
    if current_user.role == UserRole.ENTERPRISE.value:
        raise ForbiddenException(
            "Quyền truy cập bị từ chối: Chức năng này chỉ dành cho Trung tâm Chỉ huy / Điều độ viên FEC!"
        )


def get_current_user(
    auth: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: Session = Depends(get_db)
) -> User:
    """
    Extract and validate JWT Bearer token from request authorization header.
    Returns the authenticated User model instance.
    """
    if not auth or not auth.credentials:
        raise UnauthorizedException("Yêu cầu mã xác thực Bearer Token hợp lệ.")

    token = auth.credentials
    payload = decode_access_token(token)
    if not payload:
        raise UnauthorizedException("Mã xác thực Bearer Token không hợp lệ hoặc đã hết hạn.")

    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedException("Payload của mã xác thực thiếu định danh người dùng.")

    auth_service = AuthService(db)
    return auth_service.get_user_by_id(user_id)


def require_role(*allowed_roles: UserRole) -> Callable[[User], User]:
    """
    Role-Based Access Control (RBAC) dependency factory.
    Verifies that the authenticated user possesses one of the allowed roles.
    """
    allowed_values = [r.value if isinstance(r, UserRole) else str(r) for r in allowed_roles]

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_values:
            raise ForbiddenException(
                f"Quyền truy cập bị từ chối: Tài khoản '{current_user.username}' (vai trò '{current_user.role}') "
                f"không có quyền thực hiện hành động này. Yêu cầu một trong các vai trò: {allowed_values}"
            )
        return current_user

    return role_checker
