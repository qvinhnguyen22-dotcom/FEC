# -*- coding: utf-8 -*-
"""
Authentication & Authorization Service.
Handles credential verification, JWT token issuance, and user session management.
"""

from typing import Tuple
from sqlalchemy.orm import Session
from app.repositories.user_repository import UserRepository
from app.models.schema import User
from app.core.security import verify_password, create_access_token
from app.core.exceptions import UnauthorizedException, ForbiddenException
from app.schemas.auth import TokenResponse, UserResponse


class AuthService:
    """Service encapsulating user authentication and token issuance logic."""

    def __init__(self, db: Session):
        self.user_repo = UserRepository(db)

    def authenticate_user(self, username: str, password: str) -> Tuple[User, str]:
        """
        Authenticate user credentials and return (User, jwt_token).
        Raises UnauthorizedException on invalid credentials.
        Raises ForbiddenException on deactivated account.
        """
        user = self.user_repo.get_by_username(username)
        if not user:
            raise UnauthorizedException("Tên đăng nhập hoặc mật khẩu không chính xác.")

        if not verify_password(password, user.hashed_password):
            raise UnauthorizedException("Tên đăng nhập hoặc mật khẩu không chính xác.")

        if not user.is_active:
            raise ForbiddenException("Tài khoản người dùng đã bị vô hiệu hóa.")

        # Create JWT payload
        token_data = {
            "sub": user.id,
            "username": user.username,
            "role": user.role
        }
        token = create_access_token(token_data)
        return user, token

    def get_user_by_id(self, user_id: str) -> User:
        """Fetch user by ID or raise UnauthorizedException."""
        user = self.user_repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise UnauthorizedException("Người dùng không tồn tại hoặc đã bị vô hiệu hóa.")
        return user
