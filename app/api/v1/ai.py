# -*- coding: utf-8 -*-
"""API Router for Semantic AI Compiler (F06)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import require_role
from app.schemas.auth import UserRole
from app.schemas.ai import (
    CompileDirectiveRequest,
    CompileDirectiveResponse,
    ExecuteDirectiveRequest,
    ExecuteDirectiveResponse,
)
from app.services.ai_compiler.semantic_compiler_service import SemanticCompilerService

router = APIRouter(prefix="/ai", tags=["F06 - Semantic AI Compiler"])


@router.post(
    "/compile-directive",
    response_model=CompileDirectiveResponse,
    status_code=status.HTTP_200_OK,
    summary="Biên dịch khẩu lệnh chỉ huy tiếng Việt tự nhiên",
)
def compile_directive_endpoint(
    req: CompileDirectiveRequest,
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO, UserRole.WH_MGR, UserRole.EMERGENCY)),
):
    """
    Biên dịch khẩu lệnh tiếng Việt thành Intent, Constraints và Structured Optimization Payload.
    Tự động áp dụng cơ chế dự phòng cục bộ Regex Fallback khi offline hoặc không có API key.
    """
    service = SemanticCompilerService()
    # If role not explicitly given in request, adopt authenticated user's role
    if not req.actor_role and hasattr(current_user, "role"):
        req.actor_role = current_user.role
    return service.compile(req)


@router.post(
    "/execute-directive",
    response_model=ExecuteDirectiveResponse,
    status_code=status.HTTP_200_OK,
    summary="Biên dịch và tự động kích hoạt điều hành",
)
def execute_directive_endpoint(
    req: ExecuteDirectiveRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO, UserRole.EMERGENCY)),
):
    """
    Biên dịch khẩu lệnh tiếng Việt và tự động thực thi module tối ưu hóa tương ứng (VRPTW-F, MILP hoặc Hold & Protect).
    """
    service = SemanticCompilerService(db)
    if not req.actor_role and hasattr(current_user, "role"):
        req.actor_role = current_user.role
    return service.execute_directive(req, db)
