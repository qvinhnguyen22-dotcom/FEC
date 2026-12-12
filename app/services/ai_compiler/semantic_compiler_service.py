# -*- coding: utf-8 -*-
"""Semantic Compiler Service (Coordinates Tier 1 Gemini LLM, Tier 2 DB-Grounded Regex Fallback, Guardrails, and Execution)."""

from datetime import datetime, timezone
import logging
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import desc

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
from app.services.flood_intelligence.prediction_manager import FloodPredictionManager
from app.schemas.flood import ForecastRequest
from app.schemas.optimization import (
    FullOptimizationRequest,
    RouteOptimizationRequest,
    ResourceAllocationRequest,
    DispatchStrategy,
)

logger = logging.getLogger("fec.ai_compiler")


class SemanticCompilerService:
    """Orchestrator for natural language compilation with live DB grounding, safety guardrails, and dispatch execution."""

    def __init__(self, db: Optional[Session] = None):
        self.db = db
        self.llm_compiler = GeminiLLMCompiler()
        self.fallback_compiler = RegexFallbackCompiler()

    def _load_db_context(
        self,
        scenario_id: Optional[str] = None,
        dataset_version_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Load live Facility and LogisticsOrder records from DB for zero-hallucination grounding."""
        if self.db is None:
            return {}

        from app.models.schema import Facility, LogisticsOrder, Scenario

        preferred_ver_id = dataset_version_id
        if not preferred_ver_id and scenario_id:
            sc = self.db.query(Scenario).filter(Scenario.id == scenario_id).first()
            if sc:
                preferred_ver_id = sc.dataset_version_id
        if not preferred_ver_id:
            latest_sc = self.db.query(Scenario).order_by(desc(Scenario.created_at)).first()
            if latest_sc:
                preferred_ver_id = latest_sc.dataset_version_id

        all_facs = self.db.query(Facility).all()
        # Order facilities belonging to preferred dataset version first
        all_facs.sort(key=lambda f: 0 if (preferred_ver_id and f.dataset_version_id == preferred_ver_id) else 1)

        fac_list: List[Dict[str, Any]] = [
            {
                "id": f.id,
                "name": f.name,
                "facility_type": getattr(f, "facility_type", "WAREHOUSE"),
                "dataset_version_id": f.dataset_version_id,
            }
            for f in all_facs
        ]

        order_q = self.db.query(LogisticsOrder)
        if preferred_ver_id:
            orders_rows = order_q.filter(LogisticsOrder.dataset_version_id == preferred_ver_id).limit(30).all()
        else:
            orders_rows = order_q.limit(30).all()

        order_list: List[Dict[str, Any]] = [
            {
                "id": o.id,
                "customer_node_code": o.customer_node_code,
                "destination_node": o.destination_node,
                "priority": o.priority,
            }
            for o in orders_rows
        ]

        return {
            "preferred_dataset_version_id": preferred_ver_id,
            "facilities": fac_list,
            "orders": order_list,
        }

    def compile(self, req: CompileDirectiveRequest) -> CompileDirectiveResponse:
        """
        Compile user command into structured directive.
        Tries Tier 1 Gemini LLM first; if unavailable or failed, transparently falls back to Tier 2 DB-grounded Regex compiler.
        """
        provenance = "[LOCAL_RULE_BASED_FALLBACK]"
        compiled_data: Optional[CompiledDirectiveData] = None
        db_context = self._load_db_context(
            scenario_id=req.scenario_id,
            dataset_version_id=req.dataset_version_id,
        )

        if self.llm_compiler.is_available():
            try:
                compiled_data = self.llm_compiler.compile_directive(
                    user_command=req.user_command,
                    scenario_id=req.scenario_id,
                    actor_role=req.actor_role or "ROLE_DISPATCHER",
                    db_context=db_context,
                )
                provenance = "[LLM_TOOL_CALLING]"
            except Exception as e:
                logger.warning(f"LLM compilation failed, falling back to Regex compiler: {e}")

        if compiled_data is None:
            compiled_data = self.fallback_compiler.compile_directive(
                user_command=req.user_command,
                scenario_id=req.scenario_id,
                actor_role=req.actor_role or "ROLE_DISPATCHER",
                db_context=db_context,
            )
            provenance = "[LOCAL_RULE_BASED_FALLBACK]"

        # Safety Guardrails & Business Feasibility Validation
        self._apply_safety_guardrails(compiled_data, req.actor_role)

        now_iso = datetime.now(timezone.utc).isoformat()
        return CompileDirectiveResponse(
            status="SUCCESS" if compiled_data.guardrails_passed else "REJECTED_GUARDRAILS",
            data=compiled_data,
            provenance=provenance,
            timestamp=now_iso,
        )

    def execute_directive(self, req: ExecuteDirectiveRequest, db: Session) -> ExecuteDirectiveResponse:
        """Compile and immediately execute the directive through the underlying optimization engines."""
        self.db = db
        compile_req = CompileDirectiveRequest(
            user_command=req.user_command,
            scenario_id=req.scenario_id,
            dataset_version_id=req.dataset_version_id,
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

        from app.models.schema import Scenario, Facility, DatasetVersion

        # Resolve active base scenario
        base_scenario = None
        if req.scenario_id:
            base_scenario = db.query(Scenario).filter(Scenario.id == req.scenario_id).first()
        if not base_scenario:
            base_scenario = db.query(Scenario).order_by(desc(Scenario.created_at)).first()

        target_scenario_id = base_scenario.id if base_scenario else "SCENARIO_Q7_PEAK_FLOOD"
        orchestrator = OptimizationOrchestrator(db)
        execution_result: Optional[Dict[str, Any]] = None
        execution_summary = ""

        # Handle SIMULATE_SCENARIO with custom rainfall/tide directly from natural language
        if compiled_data.intent == DirectiveIntent.SIMULATE_SCENARIO and (
            compiled_data.rainfall_override_mm is not None or compiled_data.tide_override_m is not None
        ):
            ver_id = req.dataset_version_id or (base_scenario.dataset_version_id if base_scenario else None)
            if not ver_id:
                latest_v = db.query(DatasetVersion).order_by(desc(DatasetVersion.created_at)).first()
                ver_id = latest_v.id if latest_v else None
            rain_val = compiled_data.rainfall_override_mm if compiled_data.rainfall_override_mm is not None else (
                base_scenario.rainfall_accum_3h_mm if base_scenario else 85.0
            )
            tide_val = compiled_data.tide_override_m if compiled_data.tide_override_m is not None else (
                base_scenario.peak_tide_level_m if base_scenario else 1.68
            )
            budget_val = compiled_data.mitigation_budget_cap_vnd or (
                base_scenario.mitigation_budget_cap_vnd if base_scenario else 10000000
            )
            new_sc = Scenario(
                dataset_version_id=ver_id,
                name=f"AI What-If ({rain_val}mm / +{tide_val}m)",
                rainfall_accum_3h_mm=rain_val,
                peak_tide_level_m=tide_val,
                mitigation_budget_cap_vnd=budget_val,
            )
            db.add(new_sc)
            db.commit()
            db.refresh(new_sc)
            target_scenario_id = new_sc.id

            FloodPredictionManager().execute_nowcast(
                ForecastRequest(
                    scenario_id=target_scenario_id,
                    rainfall_accum_3h_mm=rain_val,
                    peak_tide_level_m=tide_val,
                    horizons_min=[30, 60, 90, 120, 180],
                    provider_name="lightgbm",
                ),
                db,
            )
            run_res = orchestrator.run_full_optimization(
                FullOptimizationRequest(
                    scenario_id=target_scenario_id,
                    resource_params=ResourceAllocationRequest(
                        scenario_id=target_scenario_id,
                        mitigation_budget_cap_vnd=budget_val,
                        priority_facility_ids=compiled_data.priority_facility_ids,
                        excluded_facility_ids=compiled_data.excluded_facility_ids,
                        facility_pump_targets=compiled_data.facility_pump_targets,
                        allocate_all_to_priority=compiled_data.allocate_all_to_priority,
                    ),
                ),
                persist_to_db=True,
            )
            execution_result = run_res.model_dump()
            execution_summary = (
                f"Đã tạo và chạy kịch bản AI What-If (Mưa {rain_val}mm, Triều +{tide_val}m): "
                f"Triển khai {run_res.resources.total_pumps_deployed} máy bơm, "
                f"NEB đạt {run_res.financial_ledger.net_economic_benefit_vnd:,} VNĐ."
            )

        elif compiled_data.intent == DirectiveIntent.TRIGGER_EMERGENCY_HOLD:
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
            # Align scenario's dataset_version_id with targeted/excluded facility if user named a facility from another cluster
            anchor_fac_ids = compiled_data.priority_facility_ids or compiled_data.excluded_facility_ids
            if anchor_fac_ids and base_scenario:
                first_fac = db.query(Facility).filter(Facility.id == anchor_fac_ids[0]).first()
                if first_fac and first_fac.dataset_version_id != base_scenario.dataset_version_id:
                    budget_val = compiled_data.mitigation_budget_cap_vnd or base_scenario.mitigation_budget_cap_vnd
                    aligned_sc = Scenario(
                        dataset_version_id=first_fac.dataset_version_id,
                        name=f"AI Điều phối: {first_fac.name[:60]} ({base_scenario.rainfall_accum_3h_mm}mm / +{base_scenario.peak_tide_level_m}m)",
                        rainfall_accum_3h_mm=base_scenario.rainfall_accum_3h_mm,
                        peak_tide_level_m=base_scenario.peak_tide_level_m,
                        mitigation_budget_cap_vnd=budget_val,
                    )
                    db.add(aligned_sc)
                    db.commit()
                    db.refresh(aligned_sc)
                    target_scenario_id = aligned_sc.id

                    FloodPredictionManager().execute_nowcast(
                        ForecastRequest(
                            scenario_id=target_scenario_id,
                            rainfall_accum_3h_mm=aligned_sc.rainfall_accum_3h_mm,
                            peak_tide_level_m=aligned_sc.peak_tide_level_m,
                            horizons_min=[30, 60, 90, 120, 180],
                            provider_name="lightgbm",
                        ),
                        db,
                    )

            res_req = ResourceAllocationRequest(
                scenario_id=target_scenario_id,
                mitigation_budget_cap_vnd=(
                    compiled_data.mitigation_budget_cap_vnd
                    if compiled_data.mitigation_budget_cap_vnd is not None
                    else (base_scenario.mitigation_budget_cap_vnd if base_scenario else 10000000)
                ),
                priority_facility_ids=compiled_data.priority_facility_ids,
                excluded_facility_ids=compiled_data.excluded_facility_ids,
                facility_pump_targets=compiled_data.facility_pump_targets,
                allocate_all_to_priority=compiled_data.allocate_all_to_priority,
            )
            full_req = FullOptimizationRequest(
                scenario_id=target_scenario_id,
                resource_params=res_req,
            )
            run_res = orchestrator.run_full_optimization(full_req, persist_to_db=True)
            execution_result = run_res.model_dump()

            prio_set = set(compiled_data.priority_facility_ids)
            excl_set = set(compiled_data.excluded_facility_ids)
            prio_protected = [
                f"{a.facility_name} ({a.pumps_allocated} bơm / {a.workers_allocated} người)"
                for a in run_res.resources.allocations
                if a.facility_id in prio_set and a.pumps_allocated > 0
            ]
            excl_zeroed = [
                f"{a.facility_name} (0 bơm)"
                for a in run_res.resources.allocations
                if a.facility_id in excl_set
            ]
            if excl_zeroed:
                execution_summary = (
                    f"Đã áp dụng ràng buộc cứng CẮT 0 MÁY BƠM cho: {', '.join(excl_zeroed)} và đồng bộ ngay xuống cổng Doanh nghiệp. "
                    f"Tổng toàn cụm: {run_res.resources.total_pumps_deployed} máy bơm, "
                    f"{run_res.resources.total_workers_deployed} nhân sự; NEB đạt {run_res.financial_ledger.net_economic_benefit_vnd:,} VNĐ."
                )
            elif compiled_data.allocate_all_to_priority and prio_protected:
                execution_summary = (
                    f"Đã DỒN TOÀN BỘ máy bơm khả dụng cho: {', '.join(prio_protected)} "
                    f"(các cơ sở khác = 0 bơm) và đồng bộ xuống cổng Doanh nghiệp; tổng NEB đạt {run_res.financial_ledger.net_economic_benefit_vnd:,} VNĐ."
                )
            elif prio_protected:
                execution_summary = (
                    f"Đã ưu tiên phân bổ máy bơm thành công cho: {', '.join(prio_protected)} và đồng bộ xuống cổng Doanh nghiệp. "
                    f"Tổng toàn cụm: {run_res.resources.total_pumps_deployed} máy bơm, "
                    f"{run_res.resources.total_workers_deployed} nhân sự; NEB đạt {run_res.financial_ledger.net_economic_benefit_vnd:,} VNĐ."
                )
            elif compiled_data.priority_facility_names and run_res.resources.total_pumps_deployed == 0:
                execution_summary = (
                    f"Đã ghi nhận ưu tiên cho {', '.join(compiled_data.priority_facility_names)}, "
                    f"nhưng hiện tại mực nước tại cơ sở dưới ngưỡng ngập (<15 cm) nên chưa cần huy động máy bơm."
                )
            else:
                execution_summary = (
                    f"Đã tối ưu hóa phân bổ máy bơm: Triển khai {run_res.resources.total_pumps_deployed} máy bơm "
                    f"và {run_res.resources.total_workers_deployed} nhân sự tại các trạm xung yếu."
                )

        else:
            # Standard logistics dispatch override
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

        # Persist active Command Center AI Copilot directive onto the Scenario so /enterprise stays 100% synchronized!
        target_sc_obj = db.query(Scenario).filter(Scenario.id == target_scenario_id).first()
        if target_sc_obj is not None and execution_result:
            import json as _json
            from app.services.business.enterprise_portal_service import _TENANT_OPT_CACHE

            res_block = execution_result.get("resources") or {}
            alloc_map = {}
            for a_item in res_block.get("allocations") or []:
                fid_key = str(a_item.get("facility_id") or "")
                if fid_key:
                    alloc_map[fid_key] = {
                        "facility_name": a_item.get("facility_name", ""),
                        "pumps_allocated": int(a_item.get("pumps_allocated") or 0),
                        "workers_allocated": int(a_item.get("workers_allocated") or 0),
                    }
            directive_payload = {
                "intent": compiled_data.intent.value,
                "command_text": req.user_command,
                "summary": execution_summary,
                "force_hold": compiled_data.intent == DirectiveIntent.TRIGGER_EMERGENCY_HOLD,
                "priority_facility_ids": list(compiled_data.priority_facility_ids or []),
                "excluded_facility_ids": list(compiled_data.excluded_facility_ids or []),
                "allocate_all_to_priority": bool(compiled_data.allocate_all_to_priority),
                "facility_pump_targets": dict(compiled_data.facility_pump_targets or {}),
                "resolved_allocations_by_facility": alloc_map,
                "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
            target_sc_obj.command_directive_json = _json.dumps(directive_payload, ensure_ascii=False)
            db.commit()
            _TENANT_OPT_CACHE.clear()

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

        # 2. Wading depth & physical hydrology safety bounds
        if data.max_allowable_wading_depth_cm is not None:
            if data.max_allowable_wading_depth_cm <= 0:
                data.guardrails_passed = False
                data.guardrail_warnings.append("Độ sâu lội nước cho phép phải lớn hơn 0 cm.")
            elif data.max_allowable_wading_depth_cm > 80.0:
                data.guardrails_passed = False
                data.guardrail_warnings.append(
                    f"Từ chối an toàn: Mực nước cho phép {data.max_allowable_wading_depth_cm}cm vượt quá giới hạn lội nước thủy kích nghiêm trọng (>80cm)."
                )

        if data.rainfall_override_mm is not None and (data.rainfall_override_mm < 0 or data.rainfall_override_mm > 500.0):
            data.guardrails_passed = False
            data.guardrail_warnings.append(
                f"Từ chối tham số phi vật lý: Lượng mưa giả lập {data.rainfall_override_mm}mm nằm ngoài biên hợp lệ [0, 500] mm."
            )
        if data.tide_override_m is not None and (data.tide_override_m < 0 or data.tide_override_m > 3.5):
            data.guardrails_passed = False
            data.guardrail_warnings.append(
                f"Từ chối tham số phi vật lý: Mực triều giả lập {data.tide_override_m}m nằm ngoài biên hợp lệ [0, 3.5] m."
            )

        # 3. Role-based check
        if data.intent == DirectiveIntent.TRIGGER_EMERGENCY_HOLD and role in ("ROLE_VIEWER", "ROLE_AUDITOR"):
            data.guardrails_passed = False
            data.guardrail_warnings.append("Vai trò hiện tại không có quyền kích hoạt Giao thức Phòng vệ Khẩn cấp.")

        # 4. Ambiguous / vague directive check (TC-ERR-07)
        has_specific_constraints = bool(
            data.priority_order_ids
            or data.priority_facility_ids
            or data.excluded_facility_ids
            or data.facility_pump_targets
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
                "Khẩu lệnh quá mơ hồ hoặc chưa khớp với tên cơ sở/đơn hàng/ràng buộc cụ thể nào "
                "(KCX/kho, đơn hàng, thời hạn SLA, mực nước lội xe, hoặc trần ngân sách). Vui lòng nêu rõ hơn."
            )
