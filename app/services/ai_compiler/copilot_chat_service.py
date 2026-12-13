# -*- coding: utf-8 -*-
"""
2-in-1 Copilot Chat Service for FEC 2.1 (Database-Grounded QA + Optimization Action Execution).

Routes each user message intelligently into:
  - Mode 'QA': Read-only live question-answering grounded 100% in real SQLite data
    (fleet vehicles, facilities/KCX/warehouses, orders, LightGBM flood depths, MILP pumps, TEEL/NEB/ROI).
    Uses Tier 1 Google Gemini with strict anti-hallucination JSON grounding, and Tier 2 deterministic
    local DB QA fallback when offline or without API key.
  - Mode 'ACTION': Compiles and executes operational commands (including exclusive 'allocate all pumps
    to 1 facility' with explicit economic trade-off warnings, priority routing, What-If simulations,
    and emergency Hold & Protect) through SemanticCompilerService + Guardrails + OR-Tools/MILP.
"""

from datetime import datetime, timezone
import json
import logging
import re
import unicodedata
from typing import Any, Dict, List, Optional
import httpx
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.models.schema import (
    Dataset,
    DatasetVersion,
    EmergencyStation,
    EnterpriseTenant,
    Facility,
    FileAsset,
    FleetVehicle,
    FloodPrediction,
    ImportBatch,
    LogisticsOrder,
    RoadSegment,
    Scenario,
    User,
)
from app.schemas.ai import (
    CopilotChatRequest,
    CopilotChatResponse,
    DirectiveIntent,
    ExecuteDirectiveRequest,
)
from app.services.ai_compiler.llm_compiler import (
    FALLBACK_GEMINI_MODEL,
    GeminiLLMCompiler,
    redact_secret_text,
)
from app.services.ai_compiler.semantic_compiler_service import SemanticCompilerService
from app.services.governance_service import GovernanceService

logger = logging.getLogger("fec.copilot_chat")

COPILOT_QA_SYSTEM_PROMPT = """Bạn là Trợ lý Hỗ Trợ Điều Phối AI của hệ thống chống ngập & logistics FEC 3.0 (Flood Economic Commander).
Nhiệm vụ: Trả lời CHÍNH XÁC các câu hỏi của người dùng dựa DUY NHẤT trên bảng JSON dữ liệu thật từ cơ sở dữ liệu (LIVE_DB_SNAPSHOT) được cung cấp.

QUY TẮC BẮT BUỘC:
1. TUYỆT ĐỐI KHÔNG tự bịa bất kỳ con số, tên kho, biển số xe, độ sâu hay khoản tiền nào không có trong LIVE_DB_SNAPSHOT.
2. Trả lời bằng tiếng Việt ngắn gọn, rõ ràng, chuyên nghiệp, dùng gạch đầu dòng khi liệt kê, định dạng số rõ ràng (VNĐ, cm, mm, m, xe, cơ sở).
3. Nếu người dùng hỏi về một doanh nghiệp/nhà máy cụ thể (VD: Nidec, Lotte, Vinamilk, Samsung, PouYuen, Tân Cảng Cát Lái, Minh Phú, Hòa Thọ...), BẮT BUỘC tra cứu trong `matched_enterprises_detail` và `enterprises_directory` (bao gồm cả dữ liệu gốc lẫn dữ liệu mới nạp từ file CSV/Excel của doanh nghiệp đó) để nêu chính xác tổng số xe (phân loại theo loại xe & giới hạn lội nước), danh sách kho/xưởng, đơn hàng và file đã nạp.
4. Nếu người dùng hỏi về quy mô hệ thống (số lượng user, số lượng doanh nghiệp, quy mô toàn hệ thống), tra cứu chính xác từ `system_scale`.
5. Nếu câu hỏi liên quan đến lý do kinh tế (vì sao kho A được cấp bơm, vì sao ROI cao/thấp, vì sao trời nắng vẫn ngập), giải thích logic từ chính dữ liệu thật (đỉnh triều, độ sâu tại kho, tồn kho, dừng chuyền, trần ngân sách).
6. Nếu người dùng hỏi thông tin thực sự không có trong snapshot, nói thật là dữ liệu hiện chưa có thông tin đó.
"""


def _strip_vn_accents(text: str) -> str:
    txt = str(text or "").replace("đ", "d").replace("Đ", "D")
    txt = unicodedata.normalize("NFD", txt)
    return "".join(ch for ch in txt if unicodedata.category(ch) != "Mn").lower()


class CopilotChatService:
    """Unified 2-in-1 Copilot handling both grounded data QA and operational command execution."""

    def __init__(self, db: Session):
        self.db = db
        self.semantic_service = SemanticCompilerService(db)
        self.llm_compiler = GeminiLLMCompiler()

    def handle_chat(self, req: CopilotChatRequest) -> CopilotChatResponse:
        now_iso = datetime.now(timezone.utc).isoformat()
        msg = req.message.strip()

        # 0. Check if Commander is asking AI FEC to inspect, analyze, or dispatch an Enterprise Exception!
        exc_resp = self._try_handle_enterprise_exception_command(msg, now_iso)
        if exc_resp is not None:
            return exc_resp

        if self._is_qa_question(msg):
            snapshot = self._build_live_snapshot(
                scenario_id=req.scenario_id,
                dataset_version_id=req.dataset_version_id,
                user_message=msg,
            )
            reply, provenance = self._answer_qa_grounded(
                message=msg,
                snapshot=snapshot,
                history=req.history,
            )
            return CopilotChatResponse(
                status="SUCCESS",
                mode="QA",
                reply=reply,
                provenance=provenance,
                scenario_id=snapshot.get("active_scenario", {}).get("id") or req.scenario_id,
                timestamp=now_iso,
            )

        # Otherwise execute as an operational command through SemanticCompilerService + Guardrails
        exec_req = ExecuteDirectiveRequest(
            user_command=msg,
            scenario_id=req.scenario_id,
            dataset_version_id=req.dataset_version_id,
            actor_role=req.actor_role or "ROLE_DISPATCHER",
            auto_execute=req.auto_execute_actions,
        )
        exec_resp = self.semantic_service.execute_directive(exec_req, self.db)

        if exec_resp.status == "REJECTED_GUARDRAILS":
            warnings_txt = "; ".join(exec_resp.data.guardrail_warnings)
            reply = (
                f"Khẩu lệnh chưa được thực thi do chưa vượt qua kiểm duyệt an toàn (Guardrails): {warnings_txt}\n"
                "Gợi ý: Bạn có thể hỏi thông tin (vd: 'Hiện có bao nhiêu xe và kho?') "
                "hoặc ra lệnh cụ thể (vd: 'Dồn toàn bộ máy bơm cho KCX Tân Thuận (fid=76)')."
            )
            return CopilotChatResponse(
                status="REJECTED_GUARDRAILS",
                mode="REJECTED_GUARDRAILS",
                reply=reply,
                provenance=exec_resp.provenance,
                directive_data=exec_resp.data,
                execution_summary=exec_resp.execution_summary,
                timestamp=now_iso,
            )

        # Extract trade-off warning if present in MILP advisory_notes
        trade_off_warning: Optional[str] = None
        if exec_resp.execution_result:
            res_block = exec_resp.execution_result.get("resources") or {}
            adv = res_block.get("advisory_notes")
            if adv and ("Trade-off" in adv or "đánh đổi" in adv or "thiếu hụt" in adv):
                trade_off_warning = adv

        suggested_tab = None
        if exec_resp.data.intent == DirectiveIntent.EMERGENCY_RESOURCE_ALLOCATION:
            suggested_tab = "tab-resources"
        elif exec_resp.data.intent in (
            DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE,
            DirectiveIntent.TRIGGER_EMERGENCY_HOLD,
        ):
            suggested_tab = "tab-fleet"

        new_sc_id = (
            exec_resp.execution_result.get("scenario_id")
            if isinstance(exec_resp.execution_result, dict)
            else req.scenario_id
        )

        reply_lines = [exec_resp.execution_summary]
        if exec_resp.data.explanation and exec_resp.data.explanation not in exec_resp.execution_summary:
            reply_lines.append(f"Chi tiết biên dịch: {exec_resp.data.explanation}")

        return CopilotChatResponse(
            status="SUCCESS",
            mode="ACTION",
            reply="\n".join(reply_lines),
            provenance=exec_resp.provenance,
            directive_data=exec_resp.data,
            execution_summary=exec_resp.execution_summary,
            execution_result=exec_resp.execution_result,
            scenario_id=new_sc_id,
            trade_off_warning=trade_off_warning,
            suggested_tab=suggested_tab,
            timestamp=now_iso,
        )

    def _try_handle_enterprise_exception_command(self, msg: str, now_iso: str) -> Optional[CopilotChatResponse]:
        """Connect AI FEC Copilot (F06) directly to EnterpriseException workflow (Read -> AI Propose -> Approve & Push)."""
        low = msg.lower()
        if not any(k in low for k in ("ngoại lệ", "exc-", "sự cố doanh nghiệp", "sự cố nhà máy", "ngoai le")):
            return None

        from app.schemas.business import EnterpriseExceptionResolveRequest
        from app.services.business.enterprise_portal_service import EnterprisePortalService

        portal = EnterprisePortalService(self.db)
        portal.ensure_ecosystem_seeded()

        all_excs = portal.list_exceptions()
        if not all_excs:
            return CopilotChatResponse(
                status="SUCCESS",
                mode="QA",
                reply="Hiện không có phiếu Sự cố Ngoại lệ nào từ các doanh nghiệp gửi về Trung tâm Chỉ huy.",
                provenance="[AI_COPILOT_EXCEPTION_SYNC]",
                timestamp=now_iso,
            )

        code_m = re.search(r"(exc-[a-z0-9\-]+)", low)
        target_exc = None
        if code_m:
            wanted = code_m.group(1).upper()
            target_exc = next((e for e in all_excs if e["exception_code"].upper() == wanted), None)
        if not target_exc:
            for e in all_excs:
                comp_low = (e.get("company_name") or "").lower()
                if any(tok in low for tok in comp_low.split() if len(tok) >= 4):
                    target_exc = e
                    break
        if not target_exc:
            target_exc = next((e for e in all_excs if e["status"] in ("OPEN", "AI_PROPOSED")), all_excs[0])

        # Case A: Commander explicitly orders to approve & push new dispatch to Enterprise
        if any(k in low for k in ("duyệt", "phê duyệt", "gửi điều phối", "đẩy về doanh nghiệp", "áp dụng phương án")):
            if target_exc["status"] == "OPEN":
                portal.ai_analyze_and_propose_exception(target_exc["id"], commander_instruction=msg)
            res = portal.resolve_exception(
                target_exc["id"],
                EnterpriseExceptionResolveRequest(
                    use_ai_proposal=True,
                    command_resolution_note=f"Chỉ huy trưởng phê duyệt phương án Trợ lý AI FEC qua khẩu lệnh: '{msg}'.",
                    resolved_by="Chỉ huy trưởng (qua Trợ lý AI FEC)",
                ),
            )
            r_exc = res["resolved_exception"]
            return CopilotChatResponse(
                status="SUCCESS",
                mode="ACTION",
                reply=(
                    f"✅ Đã phê duyệt phương án Trợ lý AI FEC và đẩy lệnh điều phối mới cho phiếu #{r_exc['exception_code']} "
                    f"({r_exc['company_name']})!\n"
                    f"• Phương án áp dụng: {r_exc['dispatch_override_mode']} (+{r_exc['extra_pumps_granted']} máy bơm chi viện).\n"
                    f"• Dữ liệu bản đồ, tuyến xe và phân bổ máy bơm đã tự động cập nhật sang trang /enterprise của {r_exc['company_name']}!"
                ),
                provenance="[AI_EXCEPTION_APPROVED_AND_PUSHED]",
                execution_summary=f"Đã phê duyệt & gửi điều phối mới cho phiếu #{r_exc['exception_code']} ({r_exc['status']})",
                execution_result={"exception_code": r_exc["exception_code"], "status": r_exc["status"]},
                timestamp=now_iso,
            )

        # Case B: Commander asks AI FEC to analyze & build a new dispatch proposal
        if any(k in low for k in ("phân tích", "cập nhật", "điều phối", "đề xuất", "xử lý", "lập phương án")):
            prop_res = portal.ai_analyze_and_propose_exception(target_exc["id"], commander_instruction=msg)
            kpis = prop_res["proposal"]["simulated_kpis"]
            return CopilotChatResponse(
                status="SUCCESS",
                mode="ACTION",
                reply=(
                    prop_res["analysis_summary"]
                    + "\n\n💡 Để gửi lệnh điều phối mới này về trang Doanh nghiệp, bạn có thể bấm nút "
                    "'✅ Phê Duyệt & Gửi Điều Phối Mới Về Doanh Nghiệp' trong Hộp thư Ngoại lệ, "
                    f"hoặc gõ ngay tại đây: 'Phê duyệt và gửi điều phối ngoại lệ #{target_exc['exception_code']} về doanh nghiệp'."
                ),
                provenance="[AI_EXCEPTION_PROPOSAL]",
                execution_summary=(
                    f"AI đã cập nhật hiện trường & lập phương án điều phối mới cho #{target_exc['exception_code']} "
                    f"(NEB={kpis.get('neb_vnd', 0):,.0f}đ, ROI={kpis.get('roi', 0)}x)"
                ),
                execution_result=prop_res["proposal"],
                timestamp=now_iso,
            )

        # Case C: Pure QA listing open exceptions
        open_list = [e for e in all_excs if e["status"] in ("OPEN", "AI_PROPOSED")]
        lines = [f"Hiện có {len(open_list)} phiếu Sự cố Ngoại lệ đang chờ xử lý trên hệ thống:"]
        for e in (open_list or all_excs[:3]):
            lines.append(
                f"• #{e['exception_code']} ({e['company_name']} • {e['status']}): {e['location_label']} "
                f"(ngập thực đo {e['reported_depth_cm']}cm) — {e['description'][:120]}"
            )
        lines.append("💡 Bạn có thể gõ: 'Phân tích ngoại lệ #EXC-001 và lập điều phối mới' để tôi cập nhật hiện trường và tính lại phương án!")
        return CopilotChatResponse(
            status="SUCCESS",
            mode="QA",
            reply="\n".join(lines),
            provenance="[AI_COPILOT_EXCEPTION_QA]",
            timestamp=now_iso,
        )

    def _is_qa_question(self, text: str) -> bool:
        """Distinguish read-only informational questions from imperative dispatch/simulation commands."""
        t = text.lower().strip()

        imperative_action_pattern = (
            r"(dồn toàn bộ|dồn hết|tập trung toàn bộ|tập trung hết|ưu tiên|phân bổ|"
            r"không phân bổ|không cấp|cấm cấp|cắt bơm|cắt máy bơm|ngừng cấp|đừng cấp|0\s*máy\s*bơm|0\s*bơm|"
            r"điều phối|cấp máy bơm|cấp bơm|khóa xe|khóa toàn bộ|hold and protect|"
            r"ngừng xuất bến|giả lập|mô phỏng|thay đổi lượng mưa|kích hoạt|"
            r"dừng chờ|chờ nước rút|không vượt ngân sách|trần ngân sách|"
            r"giao đơn.*trước|lội nước.*trên|cho xe lội)"
        )
        has_action = bool(re.search(imperative_action_pattern, t))

        question_pattern = (
            r"(bao nhiêu|mấy\b|là gì|ở đâu|tại sao|vì sao|như thế nào|"
            r"có những|gồm những|liệt kê|danh sách|cho tôi biết|cho biết|"
            r"hiện tại có|hiện có|đang có|đang ngập|ngập sâu nhất|sâu nhất|"
            r"giải thích|tóm tắt|thống kê|tình hình hiện tại|xe nào|kho nào|"
            r"cơ sở nào|đoạn đường nào|bộ dữ liệu nào|trạng thái hiện tại)"
        )
        has_question = bool(re.search(question_pattern, t)) or t.endswith("?")

        # Pure question (or "why/how many/list") without imperative override -> QA mode
        if has_question and not has_action:
            return True
        # Explicit "tại sao / vì sao" analytical question even if mentioning "máy bơm" or "phân bổ"
        if re.search(r"\b(tại sao|vì sao|giải thích)\b", t):
            return True
        return False

    def _build_live_snapshot(
        self,
        scenario_id: Optional[str] = None,
        dataset_version_id: Optional[str] = None,
        user_message: str = "",
    ) -> Dict[str, Any]:
        """Build 100% live factual snapshot from SQLite for zero-hallucination QA."""
        gov = GovernanceService(self.db)
        metrics = gov.get_dashboard_summary(scenario_id=scenario_id)
        sc_info = metrics.scenario_info or {}
        flood_kpi = metrics.flood_risk_kpi or {}
        econ_kpi = metrics.economics_kpi or {}
        ops = metrics.operational_details or {}

        # Resolve active dataset version (explicit dropdown choice takes precedence for entity inventory counts)
        active_ver_id = dataset_version_id or sc_info.get("dataset_version_id")
        dataset_name = sc_info.get("dataset_name", "Mặc định")
        if active_ver_id:
            ver_obj = self.db.query(DatasetVersion).filter(DatasetVersion.id == active_ver_id).first()
            if ver_obj and ver_obj.dataset:
                dataset_name = ver_obj.dataset.name

        if active_ver_id:
            vehicles = self.db.query(FleetVehicle).filter(FleetVehicle.dataset_version_id == active_ver_id).all()
            facilities = self.db.query(Facility).filter(Facility.dataset_version_id == active_ver_id).all()
            orders = self.db.query(LogisticsOrder).filter(LogisticsOrder.dataset_version_id == active_ver_id).all()
        else:
            vehicles = self.db.query(FleetVehicle).all()
            facilities = self.db.query(Facility).all()
            orders = self.db.query(LogisticsOrder).all()

        veh_by_type: Dict[str, int] = {}
        for v in vehicles:
            veh_by_type[v.vehicle_type] = veh_by_type.get(v.vehicle_type, 0) + 1

        peak_depth = float(flood_kpi.get("peak_depth_cm", 0.0))
        stalled_risk = sum(1 for v in vehicles if v.max_wading_depth_cm < peak_depth)

        # Merge persisted MILP pump allocation if same dataset version as active scenario
        alloc_map: Dict[str, Dict[str, Any]] = {}
        if active_ver_id == sc_info.get("dataset_version_id"):
            for a in ops.get("resource_allocations") or []:
                alloc_map[str(a.get("facility_id"))] = a

        fac_by_type: Dict[str, int] = {}
        fac_items: List[Dict[str, Any]] = []
        for f in facilities:
            ftype = getattr(f, "facility_type", "WAREHOUSE")
            fac_by_type[ftype] = fac_by_type.get(ftype, 0) + 1
            alloc = alloc_map.get(str(f.id), {})
            fac_depth = alloc.get("water_depth_cm", round(max(0.0, peak_depth - f.ground_elevation_offset_cm), 1))
            fac_items.append({
                "name": f.name,
                "facility_type": ftype,
                "ground_elevation_offset_cm": f.ground_elevation_offset_cm,
                "inventory_value_vnd": f.inventory_value_vnd,
                "hourly_downtime_loss_vnd": getattr(f, "hourly_downtime_loss_vnd", 0) or 0,
                "water_depth_cm": fac_depth,
                "pumps_allocated": alloc.get("pumps_allocated", 0),
                "workers_allocated": alloc.get("workers_allocated", 0),
                "avoided_inventory_loss_vnd": alloc.get("avoided_inventory_loss_vnd", 0),
            })

        ord_by_priority: Dict[str, int] = {}
        for o in orders:
            ord_by_priority[o.priority] = ord_by_priority.get(o.priority, 0) + 1

        # Top flooded road segments for the active scenario
        top_segments: List[Dict[str, Any]] = []
        if sc_info.get("id"):
            preds = (
                self.db.query(FloodPrediction)
                .filter(FloodPrediction.scenario_id == sc_info["id"], FloodPrediction.horizon_min == 90)
                .order_by(desc(FloodPrediction.predicted_depth_cm))
                .limit(5)
                .all()
            )
            seg_ids = [p.segment_id for p in preds]
            seg_lookup = {s.id: s for s in self.db.query(RoadSegment).filter(RoadSegment.id.in_(seg_ids)).all()} if seg_ids else {}
            for p in preds:
                seg = seg_lookup.get(p.segment_id)
                top_segments.append({
                    "segment": f"{seg.from_node} -> {seg.to_node}" if seg else p.segment_id,
                    "elevation_m": seg.elevation_m if seg else None,
                    "predicted_depth_cm": p.predicted_depth_cm,
                    "severity_level": p.severity_level,
                })

        stations = self.db.query(EmergencyStation).all()
        all_datasets = self.db.query(Dataset).order_by(desc(Dataset.created_at)).limit(10).all()
        registry_summary = []
        for ds in all_datasets:
            latest_v = (
                self.db.query(DatasetVersion)
                .filter(DatasetVersion.dataset_id == ds.id)
                .order_by(desc(DatasetVersion.version_no))
                .first()
            )
            if latest_v:
                registry_summary.append({
                    "name": ds.name,
                    "facilities": len(latest_v.facilities),
                    "vehicles": len(latest_v.fleet_vehicles),
                    "orders": len(latest_v.logistics_orders),
                })

        # --- Multi-Enterprise Federated Data Hub & Scale Metrics (ALL clusters + uploaded CSV/Excel) ---
        all_tenants = self.db.query(EnterpriseTenant).order_by(EnterpriseTenant.created_at.asc()).all()
        all_facs_db = self.db.query(Facility).all()
        all_vehs_db = self.db.query(FleetVehicle).all()
        all_ords_db = self.db.query(LogisticsOrder).all()

        facs_by_tenant: Dict[str, List[Facility]] = {}
        for f in all_facs_db:
            if f.tenant_id:
                facs_by_tenant.setdefault(f.tenant_id, []).append(f)

        vehs_by_tenant: Dict[str, List[FleetVehicle]] = {}
        for v in all_vehs_db:
            if v.tenant_id:
                vehs_by_tenant.setdefault(v.tenant_id, []).append(v)

        ords_by_tenant: Dict[str, List[LogisticsOrder]] = {}
        for o in all_ords_db:
            if o.tenant_id:
                ords_by_tenant.setdefault(o.tenant_id, []).append(o)

        # Uploaded CSV/Excel file names per tenant (from ImportBatch + FileAsset)
        uploads_by_tenant: Dict[str, List[str]] = {}
        recent_batches = (
            self.db.query(ImportBatch, FileAsset.original_name)
            .join(FileAsset, ImportBatch.file_asset_id == FileAsset.id)
            .filter(ImportBatch.tenant_id.isnot(None))
            .order_by(desc(ImportBatch.created_at))
            .limit(50)
            .all()
        )
        for batch_obj, orig_name in recent_batches:
            if batch_obj.tenant_id and orig_name:
                lst = uploads_by_tenant.setdefault(batch_obj.tenant_id, [])
                if orig_name not in lst:
                    lst.append(orig_name)

        # System scale user counts
        user_role_rows = self.db.query(User.role, func.count(User.id)).group_by(User.role).all()
        users_by_role = {str(r): int(c) for r, c in user_role_rows}
        total_users = sum(users_by_role.values())

        msg_norm = _strip_vn_accents(user_message)
        msg_tokens = {tok for tok in re.findall(r"[a-z0-9]+", msg_norm) if len(tok) >= 3}
        generic_stop = {
            "nha", "may", "kho", "cong", "ty", "bao", "nhieu", "xe", "don", "hang",
            "co", "so", "cua", "cho", "biet", "tai", "sao", "khu", "kcx", "kcn",
            "nam", "sai", "gon", "hcm", "viet", "tnhh", "van", "tai", "dien", "tu",
            "file", "csv", "excel", "du", "lieu", "he", "thong", "toan", "bo", "cac",
            "hien", "dang", "bao", "cao", "may", "bom", "ngap", "sau", "nhat",
        }
        specific_msg_tokens = msg_tokens - generic_stop

        enterprises_directory: List[Dict[str, Any]] = []
        matched_enterprises_detail: List[Dict[str, Any]] = []

        for t in all_tenants:
            t_facs = facs_by_tenant.get(t.id, [])
            t_vehs = vehs_by_tenant.get(t.id, [])
            t_ords = ords_by_tenant.get(t.id, [])
            t_v_types: Dict[str, int] = {}
            for v in t_vehs:
                t_v_types[v.vehicle_type] = t_v_types.get(v.vehicle_type, 0) + 1
            t_uploads = uploads_by_tenant.get(t.id, [])

            compact_entry = {
                "tenant_code": t.tenant_code,
                "company_name": t.company_name,
                "business_type": t.business_type,
                "subscription_tier": t.subscription_tier,
                "total_facilities": len(t_facs),
                "facility_names": [f.name for f in t_facs],
                "total_inventory_vnd": sum(int(f.inventory_value_vnd or 0) for f in t_facs),
                "total_vehicles": len(t_vehs),
                "vehicles_by_type": t_v_types,
                "total_orders": len(t_ords),
                "total_order_value_vnd": sum(int(o.order_value_vnd or 0) for o in t_ords),
                "shared_pumps_count": int(t.shared_pumps_count or 0),
                "uploaded_files": t_uploads,
            }
            enterprises_directory.append(compact_entry)

            # Check if user question matches this enterprise (by company name, code, or facility names)
            if msg_norm:
                search_hay = _strip_vn_accents(
                    f"{t.company_name} {t.tenant_code} " + " ".join(f.name for f in t_facs)
                )
                hay_tokens = set(re.findall(r"[a-z0-9]+", search_hay)) - generic_stop
                is_match = (
                    (t.tenant_code and _strip_vn_accents(t.tenant_code) in msg_norm)
                    or bool(specific_msg_tokens & hay_tokens)
                )
                if is_match and len(matched_enterprises_detail) < 5:
                    matched_enterprises_detail.append({
                        **compact_entry,
                        "facilities_detail": [
                            {
                                "name": f.name,
                                "facility_type": f.facility_type,
                                "lat": f.lat,
                                "lng": f.lng,
                                "inventory_value_vnd": int(f.inventory_value_vnd or 0),
                                "hourly_downtime_loss_vnd": int(f.hourly_downtime_loss_vnd or 0),
                                "fixed_pumps": int(f.fixed_pumps or 0),
                            }
                            for f in t_facs
                        ],
                        "vehicles_detail": [
                            {
                                "plate_hash": v.plate_no_hash,
                                "vehicle_type": v.vehicle_type,
                                "max_payload_kg": float(v.max_payload_kg or 0),
                                "max_wading_depth_cm": float(v.max_wading_depth_cm or 0),
                                "status": v.current_status,
                            }
                            for v in t_vehs
                        ],
                        "orders_detail": [
                            {
                                "destination": o.destination_node,
                                "order_value_vnd": int(o.order_value_vnd or 0),
                                "weight_kg": float(o.weight_kg or 0),
                                "priority": o.priority,
                            }
                            for o in t_ords
                        ],
                    })

        return {
            "active_dataset_name": dataset_name,
            "active_dataset_version_id": active_ver_id,
            "active_scenario": sc_info,
            "operating_mode": ops.get("operating_mode", "FLOOD_DISPATCH"),
            "system_scale": {
                "total_enterprises": len(all_tenants),
                "total_users": total_users,
                "users_by_role": users_by_role,
                "total_facilities_all_clusters": len(all_facs_db),
                "total_vehicles_all_clusters": len(all_vehs_db),
                "total_orders_all_clusters": len(all_ords_db),
            },
            "matched_enterprises_detail": matched_enterprises_detail,
            "enterprises_directory": enterprises_directory,
            "flood_risk": {
                "peak_depth_cm": peak_depth,
                "risk_tier": flood_kpi.get("risk_tier"),
                "rainfall_accum_3h_mm": sc_info.get("rainfall_accum_3h_mm"),
                "peak_tide_level_m": sc_info.get("peak_tide_level_m"),
                "top_flooded_segments": top_segments,
            },
            "fleet": {
                "total_vehicles": len(vehicles),
                "by_type": veh_by_type,
                "stalled_risk_count": stalled_risk,
                "safe_wading_count": len(vehicles) - stalled_risk,
                "min_wading_depth_cm": min((v.max_wading_depth_cm for v in vehicles), default=0.0),
                "max_wading_depth_cm": max((v.max_wading_depth_cm for v in vehicles), default=0.0),
            },
            "facilities": {
                "total_facilities": len(facilities),
                "by_type": fac_by_type,
                "total_inventory_value_vnd": sum(f.inventory_value_vnd for f in facilities),
                "items": fac_items,
            },
            "orders": {
                "total_orders": len(orders),
                "by_priority": ord_by_priority,
                "total_order_value_vnd": sum(o.order_value_vnd for o in orders),
            },
            "emergency_resources": {
                "total_stations": len(stations),
                "total_pumps_available": sum(s.mobile_pumps_count for s in stations),
                "total_pumps_deployed": ops.get("total_pumps_deployed", 0),
                "total_workers_deployed": ops.get("total_workers_deployed", 0),
            },
            "economics": econ_kpi,
            "all_datasets_in_registry": registry_summary,
        }

    def _answer_qa_grounded(
        self,
        message: str,
        snapshot: Dict[str, Any],
        history: List[Any],
    ) -> tuple[str, str]:
        """Answer QA using Tier 1 Google Gemini grounded on live SQLite snapshot, with Tier 2 local DB fallback."""
        api_key = self.llm_compiler._resolve_api_key()
        if api_key:
            primary_model = self.llm_compiler._resolve_model_name()
            candidate_models = [primary_model]
            if FALLBACK_GEMINI_MODEL not in candidate_models:
                candidate_models.append(FALLBACK_GEMINI_MODEL)

            contents = []
            contents.append({
                "role": "user",
                "parts": [{"text": f"LIVE_DB_SNAPSHOT (dữ liệu thật từ SQLite):\n{json.dumps(snapshot, ensure_ascii=False)}"}],
            })
            contents.append({
                "role": "model",
                "parts": [{"text": "Đã nhận dữ liệu thật từ hệ thống FEC 2.1. Tôi sẽ chỉ trả lời chính xác dựa trên snapshot này."}],
            })
            for h in history[-6:]:
                role = "model" if getattr(h, "role", "") == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": str(getattr(h, "content", ""))}]})
            contents.append({"role": "user", "parts": [{"text": message}]})

            payload = {
                "contents": contents,
                "systemInstruction": {"parts": [{"text": COPILOT_QA_SYSTEM_PROMPT}]},
                "generationConfig": {"temperature": 0.15},
            }

            for model_name in candidate_models:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
                try:
                    req_headers = {
                        "Connection": "close",
                        "Content-Type": "application/json",
                        "x-goog-api-key": api_key,
                    }
                    with httpx.Client(timeout=15.0, headers=req_headers) as client:
                        resp = client.post(url, json=payload)
                        resp.raise_for_status()
                        data = resp.json()
                        candidates = data.get("candidates", [])
                        if candidates:
                            txt = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                            if txt:
                                return txt, "[LLM_GROUNDED_QA]"
                except Exception as exc:
                    safe_exc = redact_secret_text(exc, api_key)
                    logger.warning(f"Gemini Copilot QA ({model_name}) failed: {safe_exc}")

        return self._answer_qa_local_deterministic(message, snapshot), "[LOCAL_DB_QA]"

    def _answer_qa_local_deterministic(self, message: str, snap: Dict[str, Any]) -> str:
        """100% factual local DB QA fallback (runs offline & in automated tests)."""
        t = message.lower()
        ds_name = snap["active_dataset_name"]
        fleet = snap["fleet"]
        facs = snap["facilities"]
        ords = snap["orders"]
        flood = snap["flood_risk"]
        econ = snap["economics"]
        res = snap["emergency_resources"]
        matched_ents = snap.get("matched_enterprises_detail") or []
        scale = snap.get("system_scale") or {}

        sections: List[str] = []

        # Priority 1: If user specifically asked about one or more enterprises (e.g., Nidec, Lotte, Vinamilk...)
        if matched_ents:
            for ent in matched_ents:
                v_types = ", ".join(f"{k}: {v} xe" for k, v in (ent.get("vehicles_by_type") or {}).items()) or "chưa có"
                fac_list = "\n".join(
                    f"  • {f['name']} ({f['facility_type']}): tồn kho {f['inventory_value_vnd']:,} VNĐ"
                    for f in (ent.get("facilities_detail") or [])
                )
                upload_note = (
                    f"\n• **Tệp CSV/Excel đã nạp:** {', '.join(ent['uploaded_files'])}"
                    if ent.get("uploaded_files")
                    else ""
                )
                sections.append(
                    f"🏢 **{ent['company_name']} (`{ent['tenant_code']}` — {ent['subscription_tier']}):**\n"
                    f"• **Đội xe:** **{ent['total_vehicles']} xe** ({v_types}).\n"
                    f"• **Kho / Nhà máy:** **{ent['total_facilities']} cơ sở** (tổng tồn kho {ent['total_inventory_vnd']:,} VNĐ):\n{fac_list}\n"
                    f"• **Đơn hàng:** **{ent['total_orders']} đơn** (tổng giá trị {ent['total_order_value_vnd']:,} VNĐ).{upload_note}"
                )
            return "\n\n".join(sections)

        if any(k in t for k in ("user", "người dùng", "tài khoản", "bao nhiêu doanh nghiệp", "quy mô")):
            roles_str = ", ".join(f"{k}: {v}" for k, v in (scale.get("users_by_role") or {}).items())
            sections.append(
                f"👥 **Quy mô toàn hệ thống FEC 3.0 (SQL thực):**\n"
                f"• **Tổng người dùng:** **{scale.get('total_users', 0):,} users** ({roles_str}).\n"
                f"• **Tổng doanh nghiệp:** **{scale.get('total_enterprises', 0)} doanh nghiệp** | "
                f"**{scale.get('total_facilities_all_clusters', 0)} kho/nhà máy** | "
                f"**{scale.get('total_vehicles_all_clusters', 0)} xe** | "
                f"**{scale.get('total_orders_all_clusters', 0)} đơn hàng**."
            )

        if any(k in t for k in ("xe", "đội xe", "phương tiện", "vận tải", "thủy kích")):
            types_str = ", ".join(f"{k}: {v} xe" for k, v in fleet["by_type"].items()) or "chưa có"
            sections.append(
                f"🚚 **Đội xe ({ds_name}):** Tổng cộng **{fleet['total_vehicles']} xe** ({types_str}). "
                f"Trần lội nước: {fleet['min_wading_depth_cm']:.0f}–{fleet['max_wading_depth_cm']:.0f} cm; "
                f"hiện có **{fleet['stalled_risk_count']} xe** cần né ngập và **{fleet['safe_wading_count']} xe** an toàn."
            )

        if any(k in t for k in ("kho", "kcx", "kcn", "nhà xưởng", "cơ sở", "máy bơm", "nhân lực")):
            fac_lines = []
            sorted_facs = sorted(facs["items"], key=lambda x: x["water_depth_cm"], reverse=True)
            for item in sorted_facs[:6]:
                fac_lines.append(
                    f"  • {item['name']} ({item['facility_type']}): ngập {item['water_depth_cm']} cm, "
                    f"tồn kho {item['inventory_value_vnd']:,} đ, cấp {item['pumps_allocated']} bơm / {item['workers_allocated']} người."
                )
            sections.append(
                f"🏭 **Cơ sở / KCX / Kho ({ds_name}):** Tổng **{facs['total_facilities']} cơ sở** "
                f"(tổng tồn kho {facs['total_inventory_value_vnd']:,} đ). "
                f"Máy bơm đang triển khai: **{res['total_pumps_deployed']} / {res['total_pumps_available']}** máy "
                f"({res['total_workers_deployed']} nhân lực).\n" + ("\n".join(fac_lines) if fac_lines else "")
            )

        if any(k in t for k in ("đơn hàng", "đơn ", "giao hàng", "sla")):
            pri_str = ", ".join(f"{k}: {v}" for k, v in ords["by_priority"].items()) or "không có"
            sections.append(
                f"📦 **Đơn hàng ({ds_name}):** Tổng **{ords['total_orders']} đơn** ({pri_str}), "
                f"tổng giá trị **{ords['total_order_value_vnd']:,} VNĐ**."
            )

        if any(k in t for k in ("ngập", "độ sâu", "mưa", "triều", "đoạn đường", "thời tiết")):
            top_seg_txt = ""
            if flood["top_flooded_segments"]:
                s0 = flood["top_flooded_segments"][0]
                top_seg_txt = f" Đoạn ngập sâu nhất: {s0['segment']} ({s0['predicted_depth_cm']} cm)."
            sections.append(
                f"🌊 **Rủi ro ngập hiện tại:** Đỉnh ngập dự báo **{flood['peak_depth_cm']} cm** ({flood['risk_tier']}), "
                f"mưa 3h = {flood['rainfall_accum_3h_mm']} mm, đỉnh triều = +{flood['peak_tide_level_m']} m, "
                f"trạng thái vận hành: **{snap['operating_mode']}**.{top_seg_txt}"
            )

        if any(k in t for k in ("tiền", "teel", "neb", "roi", "thiệt hại", "lợi ích", "kinh tế", "chi phí")):
            sections.append(
                f"💰 **Kinh tế vi mô (F03):** TEEL cơ sở **{econ.get('baseline_teel_vnd', 0):,} VNĐ** → "
                f"Sau tối ưu **{econ.get('optimized_teel_vnd', 0):,} VNĐ** | "
                f"Lợi ích ròng NEB: **{econ.get('net_economic_benefit_vnd', 0):,} VNĐ** "
                f"(Chi phí bơm: {econ.get('total_mitigation_cost_vnd', 0):,} VNĐ, ROI: **{econ.get('roi_multiplier', '0.0x')}**)."
            )

        if any(k in t for k in ("bộ dữ liệu", "dataset", "cụm nào")):
            ds_lines = [
                f"  • {d['name']}: {d['facilities']} cơ sở, {d['vehicles']} xe, {d['orders']} đơn"
                for d in snap["all_datasets_in_registry"]
            ]
            sections.append("🗂️ **Các bộ dữ liệu hiện có trong hệ thống:**\n" + "\n".join(ds_lines))

        if not sections:
            sections.append(
                f"📊 **Tóm tắt nhanh ({ds_name}):**\n"
                f"• **Đội xe:** {fleet['total_vehicles']} xe ({fleet['stalled_risk_count']} xe cần né ngập).\n"
                f"• **Cơ sở / KCX / Kho:** {facs['total_facilities']} cơ sở | Máy bơm đang dùng: {res['total_pumps_deployed']} máy.\n"
                f"• **Đơn hàng:** {ords['total_orders']} đơn ({ords['total_order_value_vnd']:,} VNĐ).\n"
                f"• **Ngập dự báo:** Max {flood['peak_depth_cm']} cm ({flood['risk_tier']}) — Mưa {flood['rainfall_accum_3h_mm']} mm, Triều +{flood['peak_tide_level_m']} m.\n"
                f"• **Kinh tế:** NEB = {econ.get('net_economic_benefit_vnd', 0):,} VNĐ (ROI {econ.get('roi_multiplier', '0.0x')})."
            )

        return "\n\n".join(sections)
