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
    CopilotChatRequest,
    CopilotChatResponse,
)
from app.services.ai_compiler.semantic_compiler_service import SemanticCompilerService
from app.services.ai_compiler.copilot_chat_service import CopilotChatService

router = APIRouter(prefix="/ai", tags=["F06 - Semantic AI Compiler"])


@router.post(
    "/compile-directive",
    response_model=CompileDirectiveResponse,
    status_code=status.HTTP_200_OK,
    summary="Biên dịch khẩu lệnh chỉ huy tiếng Việt tự nhiên",
)
def compile_directive_endpoint(
    req: CompileDirectiveRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO, UserRole.WH_MGR, UserRole.EMERGENCY)),
):
    """
    Biên dịch khẩu lệnh tiếng Việt thành Intent, Constraints và Structured Optimization Payload.
    Tự động tra cứu danh sách cơ sở/đơn hàng thật từ CSDL cho cả Gemini LLM (Tầng 1) và Regex Fallback (Tầng 2).
    """
    service = SemanticCompilerService(db)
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


@router.post(
    "/chat",
    response_model=CopilotChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Trợ lý AI Copilot 2-trong-1 (Hỏi–Đáp số liệu thật từ CSDL + Thực thi điều phối)",
)
def copilot_chat_endpoint(
    req: CopilotChatRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO, UserRole.WH_MGR, UserRole.EMERGENCY)),
):
    """
    Chatbot 2-trong-1 đồng bộ cho cả Khung Chat nổi và Thanh lệnh nhanh Zone 1:
    - Tự nhận diện câu hỏi thông tin (số xe, kho, đơn hàng, độ sâu ngập, NEB/ROI) -> trả lời chính xác từ SQLite.
    - Tự nhận diện khẩu lệnh điều phối (ưu tiên cơ sở, dồn toàn bộ máy bơm kèm cảnh báo trade-off, giả lập mưa/triều, Hold & Protect) -> chạy OR-Tools/MILP.
    """
    if not req.actor_role and hasattr(current_user, "role"):
        req.actor_role = current_user.role
    service = CopilotChatService(db)
    resp = service.handle_chat(req)
    if getattr(resp, "mode", "") == "COMMAND_EXECUTED":
        from app.services.realtime_event_bus import event_bus
        event_bus.publish("SCENARIO_UPDATED", {"scenario_id": req.scenario_id, "source": "AI_COPILOT"})
    return resp
