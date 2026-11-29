# -*- coding: utf-8 -*-
"""
Authentication & Authorization Service.
Handles credential verification (Email or Username), Registration, JWT token issuance, and user session management.
"""

from typing import Optional, Tuple
import uuid
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.repositories.user_repository import UserRepository
from app.models.schema import DatasetVersion, EmergencyStation, User
from app.core.security import verify_password, get_password_hash, create_access_token
from app.core.exceptions import UnauthorizedException, ForbiddenException, ValidationException
from app.schemas.auth import RegisterAccountRequest, UserRole


class AuthService:
    """Service encapsulating user authentication, registration, and token issuance logic."""

    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)

    def _find_by_login_identifier(self, identifier: str) -> Optional[User]:
        clean = identifier.strip()
        user = self.user_repo.get_by_username(clean)
        if not user:
            user = self.db.scalars(
                select(User).where(func.lower(User.email) == clean.lower())
            ).first()
        return user

    def authenticate_user(self, username: str, password: str) -> Tuple[User, str]:
        """
        Authenticate user credentials (accepts either Email or Username) and return (User, jwt_token).
        Raises UnauthorizedException on invalid credentials.
        Raises ForbiddenException on deactivated account.
        """
        user = self._find_by_login_identifier(username)
        if not user and "@" in username:
            from app.services.business.enterprise_portal_service import EnterprisePortalService
            EnterprisePortalService(self.db).ensure_ecosystem_seeded()
            user = self._find_by_login_identifier(username)

        if not user:
            raise UnauthorizedException("Email / Tên đăng nhập hoặc mật khẩu không chính xác.")

        if not verify_password(password, user.hashed_password):
            raise UnauthorizedException("Email / Tên đăng nhập hoặc mật khẩu không chính xác.")

        if not user.is_active:
            raise ForbiddenException("Tài khoản người dùng đã bị vô hiệu hóa.")

        token_data = {
            "sub": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "tenant_id": getattr(user, "tenant_id", None),
        }
        token = create_access_token(token_data)
        return user, token

    def register_account(self, req: RegisterAccountRequest) -> Tuple[User, str]:
        """Register a new Enterprise account (creates Tenant + User) or Rescue Partner account (Station + User)."""
        email_clean = req.email.strip().lower()
        if "@" not in email_clean:
            raise ValidationException("Địa chỉ Email không hợp lệ.")
        if self._find_by_login_identifier(email_clean):
            raise ValidationException(f"Email '{email_clean}' đã được đăng ký trên hệ thống.")

        base_uname = email_clean.split("@")[0].replace(".", "_").replace("-", "_")[:40]
        uname = base_uname
        if self.user_repo.get_by_username(uname):
            uname = f"{base_uname}_{uuid.uuid4().hex[:4]}"

        acc_type = (req.account_type or "ENTERPRISE").strip().upper()
        tenant_id_val = None
        station_name_val = None

        if acc_type == "RESCUE":
            role_val = UserRole.EMERGENCY.value
            station_name_val = (req.station_name or f"Đội Cứu Hộ {req.full_name}").strip()
            first_ver = self.db.scalars(select(DatasetVersion).order_by(DatasetVersion.created_at.asc())).first()
            self.db.add(
                EmergencyStation(
                    dataset_version_id=first_ver.id if first_ver else None,
                    station_kind="RESCUE_PARTNER",
                    name=station_name_val,
                    lat=req.lat,
                    lng=req.lng,
                    tow_trucks_count=2,
                    mobile_pumps_count=2,
                    response_teams_count=4,
                )
            )
            self.db.flush()
        else:
            from app.schemas.business import EnterpriseCreateRequest, EnterpriseTier
            from app.services.business.enterprise_portal_service import EnterprisePortalService

            role_val = UserRole.ENTERPRISE.value
            tier_str = (req.subscription_tier or "ENT_PRO").strip().upper()
            if tier_str not in ("ENT_PLUS", "ENT_PRO", "ENT_ULTRA"):
                tier_str = "ENT_PRO"
            comp_name = (req.company_name or f"Doanh nghiệp {req.full_name}").strip()
            ent_ws = EnterprisePortalService(self.db).create_tenant(
                EnterpriseCreateRequest(
                    company_name=comp_name,
                    business_type=req.business_type,
                    tax_code=req.tax_code,
                    contact_person=req.full_name,
                    contact_phone=req.phone_number,
                    dataset_version_id=req.dataset_version_id,
                    subscription_tier=EnterpriseTier(tier_str),
                )
            )
            tenant_id_val = ent_ws["tenant"]["id"]

        new_user = User(
            username=uname,
            email=email_clean,
            hashed_password=get_password_hash(req.password),
            full_name=req.full_name.strip(),
            role=role_val,
            tenant_id=tenant_id_val,
            station_name=station_name_val,
            is_active=True,
        )
        self.db.add(new_user)
        self.db.commit()
        self.db.refresh(new_user)

        token_data = {
            "sub": new_user.id,
            "username": new_user.username,
            "email": new_user.email,
            "role": new_user.role,
            "tenant_id": new_user.tenant_id,
        }
        return new_user, create_access_token(token_data)

    def get_user_by_id(self, user_id: str) -> User:
        """Fetch user by ID or raise UnauthorizedException."""
        user = self.user_repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise UnauthorizedException("Người dùng không tồn tại hoặc đã bị vô hiệu hóa.")
        return user
