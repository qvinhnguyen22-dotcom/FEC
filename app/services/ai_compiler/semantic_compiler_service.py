# -*- coding: utf-8 -*-
"""Semantic Compiler Service (Coordinates LLM Tool Calling, Local Regex Fallback, Guardrails, and Execution)."""

from datetime import datetime, timezone
import logging
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from app.schemas.ai import (
    DirectiveIntent,
    CompiledDirectiveData,
    CompileDirectiveRequest,
    CompileDirectiveResponse,
    ExecuteDirectiveRequest,
    ExecuteDirectiveResponse,
)
from app.services.ai_compiler.regex_fallback_compiler import RegexFallbackCompiler
from app.services.ai_compiler.llm_compiler import GeminiLLMCompiler
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator
from app.schemas.optimization import (
    FullOptimizationRequest,
    RouteOptimizationRequest,
    ResourceAllocationRequest,
    DispatchStrategy,
)

logger = logging.getLogger("fec.ai_compiler")


class SemanticCompilerService:
    """Orchestrator for natural language compilation with safety guardrails and dispatch execution."""

    def __init__(self, db: Optional[Session] = None):
        self.db = db
        self.llm_compiler = GeminiLLMCompiler()
        self.fallback_compiler = RegexFallbackCompiler()

    def compile(self, req: CompileDirectiveRequest) -> CompileDirectiveResponse:
        """
        Compile user command into structured directive.
        Tries Gemini LLM first; if unavailable or failed, transparently falls back to local Regex compiler.
        """
        provenance = "[LOCAL_RULE_BASED_FALLBACK]"
        compiled_data: Optional[CompiledDirectiveData] = None

        if self.llm_compiler.is_available():
            try:
                compiled_data = self.llm_compiler.compile_directive(
                    user_command=req.user_command,
                    scenario_id=req.scenario_id,
                    actor_role=req.actor_role or "ROLE_DISPATCHER",
                )
                provenance = "[LLM_TOOL_CALLING]"
            except Exception as e:
                logger.warning(f"LLM compilation failed, falling back to Regex compiler: {e}")

        if compiled_data is None:
            compiled_data = self.fallback_compiler.compile_directive(
                user_command=req.user_command,
                scenario_id=req.scenario_id,
                actor_role=req.actor_role or "ROLE_DISPATCHER",
            )
            provenance = "[LOCAL_RULE_BASED_FALLBACK]"

        # Safety Guardrails & Business Feasibility Validation
        self._apply_safety_guardrails(compiled_data, req.actor_role)

        now_iso = datetime.now(timezone.utc).isoformat()
        return CompileDirectiveResponse(
            status="SUCCESS",
            data=compiled_data,
            provenance=provenance,
            timestamp=now_iso,
        )

    def execute_directive(self, req: ExecuteDirectiveRequest, db: Session) -> ExecuteDirectiveResponse:
        """Compile and immediately execute the directive through the underlying optimization engines."""
        compile_req = CompileDirectiveRequest(
            user_command=req.user_command,
            scenario_id=req.scenario_id,
            actor_role=req.actor_role,
        )
        compiled_res = self.compile(compile_req)
        compiled_data = compiled_res.data

        if not compiled_data.guardrails_passed:
            return ExecuteDirectiveResponse(
                status="REJECTED_GUARDRAILS",
                data=compiled_data,
                execution_result=None,
                execution_summary=f"Khẩu lệnh bị từ chối do vi phạm an toàn: {'; '.join(compiled_data.guardrail_warnings)}",
                provenance=compiled_res.provenance,
                timestamp=compiled_res.timestamp,
            )

        # Dispatch execution
        orchestrator = OptimizationOrchestrator(db)
        execution_result: Optional[Dict[str, Any]] = None
        execution_summary = ""

        # Resolve scenario ID
        target_scenario_id = req.scenario_id
        if not target_scenario_id:
            from app.models.schema import Scenario
            first_sc = db.query(Scenario).first()
            target_scenario_id = first_sc.id if first_sc else "SCENARIO_Q7_PEAK_FLOOD"

        if compiled_data.intent == DirectiveIntent.TRIGGER_EMERGENCY_HOLD:
            route_req = RouteOptimizationRequest(
                scenario_id=target_scenario_id,
                force_contingency=True,
            )
            full_req = FullOptimizationRequest(
                scenario_id=target_scenario_id,
                route_params=route_req,
            )
            run_res = orchestrator.run_full_optimization(full_req, persist_to_db=True)
            execution_result = run_res.model_dump()
            execution_summary = (
                "Đã kích hoạt thành công Giao thức Phòng vệ Khẩn cấp HOLD & PROTECT: "
                "Toàn bộ phương tiện tạm khóa tại bến bãi; phát lệnh miễn trừ SLA Force Majeure."
            )

        elif compiled_data.intent == DirectiveIntent.EMERGENCY_RESOURCE_ALLOCATION:
            res_req = ResourceAllocationRequest(
                scenario_id=target_scenario_id,
                mitigation_budget_cap_vnd=compiled_data.mitigation_budget_cap_vnd or 10000000,
            )
            full_req = FullOptimizationRequest(
                scenario_id=target_scenario_id,
                resource_params=res_req,
            )
            run_res = orchestrator.run_full_optimization(full_req, persist_to_db=True)
            execution_result = run_res.model_dump()
            execution_summary = (
                f"Đã tối ưu hóa phân bổ máy bơm: Triển khai {run_res.resources.total_pumps_deployed} máy bơm "
                f"và {run_res.resources.total_workers_deployed} nhân sự tại các trạm xung yếu."
            )

        else:
            # Standard logistics dispatch override or simulation
            strategy = DispatchStrategy.HOLD_AND_WAIT if compiled_data.hold_policy_if_flooded else DispatchStrategy.DYNAMIC_REROUTE
            route_req = RouteOptimizationRequest(
                scenario_id=target_scenario_id,
                max_allowable_wading_depth_cm=compiled_data.max_allowable_wading_depth_cm or 35.0,
                overtime_budget_cap_vnd=compiled_data.overtime_budget_cap_vnd or 10000000,
                strategy_preference=strategy,
            )
            full_req = FullOptimizationRequest(
                scenario_id=target_scenario_id,
                route_params=route_req,
            )
            run_res = orchestrator.run_full_optimization(full_req, persist_to_db=True)
            execution_result = run_res.model_dump()
            execution_summary = (
                f"Đã thực thi điều phối né ngập: Phục vụ {run_res.routing.total_orders_serviced} đơn hàng, "
                f"lợi ích kinh tế ròng (NEB) đạt {run_res.financial_ledger.net_economic_benefit_vnd:,} VNĐ, "
                f"ROI {run_res.financial_ledger.roi_multiplier}."
            )

        return ExecuteDirectiveResponse(
            status="SUCCESS",
            data=compiled_data,
            execution_result=execution_result,
            execution_summary=execution_summary,
            provenance=compiled_res.provenance,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def _apply_safety_guardrails(self, data: CompiledDirectiveData, role: Optional[str]):
        """Inspect and enforce physical and financial safety boundaries."""
        # 1. Budget bounds
        if data.overtime_budget_cap_vnd is not None and data.overtime_budget_cap_vnd < 0:
            data.guardrails_passed = False
            data.guardrail_warnings.append("Trần ngân sách làm thêm giờ không thể là giá trị âm.")
        if data.mitigation_budget_cap_vnd is not None and data.mitigation_budget_cap_vnd < 0:
            data.guardrails_passed = False
            data.guardrail_warnings.append("Trần ngân sách phòng hộ máy bơm không thể là giá trị âm.")

        if data.overtime_budget_cap_vnd is not None and data.overtime_budget_cap_vnd > 200_000_000:
            data.guardrail_warnings.append("Ngân sách làm thêm vượt ngưỡng 200 triệu VNĐ, cần xác nhận của CFO.")
        if data.mitigation_budget_cap_vnd is not None and data.mitigation_budget_cap_vnd > 500_000_000:
            data.guardrail_warnings.append("Ngân sách phòng hộ vượt ngưỡng 500 triệu VNĐ, cần phê duyệt ban giám đốc.")

        # 2. Wading depth safety bounds
        if data.max_allowable_wading_depth_cm is not None:
            if data.max_allowable_wading_depth_cm <= 0:
                data.guardrails_passed = False
                data.guardrail_warnings.append("Độ sâu lội nước cho phép phải lớn hơn 0 cm.")
            elif data.max_allowable_wading_depth_cm > 80.0:
                data.guardrail_warnings.append(
                    f"Cảnh báo an toàn: Mực nước cho phép {data.max_allowable_wading_depth_cm}cm vượt quá giới hạn lội nước của đa số phương tiện tải nhẹ."
                )

        # 3. Role-based check
        if data.intent == DirectiveIntent.TRIGGER_EMERGENCY_HOLD and role in ("ROLE_VIEWER", "ROLE_AUDITOR"):
            data.guardrails_passed = False
            data.guardrail_warnings.append("Vai trò hiện tại không có quyền kích hoạt Giao thức Phòng vệ Khẩn cấp.")

        # 4. Ambiguous / vague directive check (TC-ERR-07)
        has_specific_constraints = bool(
            data.priority_order_ids
            or data.priority_criteria
            or data.deadline_overrides
            or (data.max_allowable_wading_depth_cm is not None)
            or (data.overtime_budget_cap_vnd is not None)
            or (data.mitigation_budget_cap_vnd is not None)
            or data.hold_policy_if_flooded
            or (data.rainfall_override_mm is not None)
            or (data.tide_override_m is not None)
        )
        if not has_specific_constraints and data.intent == DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE:
            data.guardrails_passed = False
            data.guardrail_warnings.append(
                "Khẩu lệnh quá mơ hồ hoặc chưa có ràng buộc điều hành cụ thể (đơn hàng, thời hạn SLA, "
                "mực nước lội xe, hoặc trần ngân sách). Vui lòng cung cấp chỉ thị chi tiết hơn."
            )
