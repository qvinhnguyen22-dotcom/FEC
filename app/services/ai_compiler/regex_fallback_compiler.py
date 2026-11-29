# -*- coding: utf-8 -*-
"""Local Rule-Based, Regex & Dynamic DB-Grounded Semantic Compiler (Tier 2 Fallback)."""

import re
from typing import Optional, Dict, Any, List
from app.schemas.ai import (
    DirectiveIntent,
    DeadlineOverride,
    CompiledDirectiveData,
)
from app.services.ai_compiler.compiler_interface import BaseSemanticCompiler
from app.services.ai_compiler.entity_matcher import (
    match_facilities_in_command,
    match_orders_in_command,
)


class RegexFallbackCompiler(BaseSemanticCompiler):
    """
    Deterministic Tier 2 Vietnamese compiler grounded against live database entities.
    Guarantees <10ms execution, zero external dependency, and automatic recognition of
    any newly uploaded facilities/orders from Data Center.
    """

    def compile_directive(
        self,
        user_command: str,
        scenario_id: Optional[str] = None,
        actor_role: str = "ROLE_DISPATCHER",
        db_context: Optional[Dict[str, Any]] = None,
    ) -> CompiledDirectiveData:
        cmd_lower = user_command.lower().strip()
        warnings: List[str] = []

        # 1. Dynamic DB Entity Matching (Facilities & Orders)
        facilities = (db_context or {}).get("facilities") or []
        orders_db = (db_context or {}).get("orders") or []
        preferred_ver_id = (db_context or {}).get("preferred_dataset_version_id")

        matched_facilities = match_facilities_in_command(
            user_command=user_command,
            facilities=facilities,
            preferred_dataset_version_id=preferred_ver_id,
        )
        is_negated_pump_cmd = bool(
            re.search(
                r"(không phân bổ|không cấp|cấm cấp|cắt bơm|cắt máy bơm|ngừng cấp|đừng cấp|không chia|0\s*máy\s*bơm|0\s*bơm)",
                cmd_lower,
            )
        )
        exact_pump_match = re.search(
            r"(?:phân bổ|cấp|điều|gửi|bố trí|cho)\s*(?:đúng|chính xác|tổng cộng)?\s*(\d+)\s*(?:máy\s*bơm|bơm)",
            cmd_lower,
        )
        exact_pump_num = int(exact_pump_match.group(1)) if exact_pump_match else None
        if exact_pump_num == 0:
            is_negated_pump_cmd = True

        excluded_facility_ids: List[str] = []
        excluded_facility_names: List[str] = []
        facility_pump_targets: Dict[str, int] = {}
        if is_negated_pump_cmd:
            excluded_facility_ids = [str(f["id"]) for f in matched_facilities]
            excluded_facility_names = [str(f["name"]) for f in matched_facilities]
            priority_facility_ids = []
            priority_facility_names = []
        else:
            priority_facility_ids = [str(f["id"]) for f in matched_facilities]
            priority_facility_names = [str(f["name"]) for f in matched_facilities]
            if exact_pump_num is not None and exact_pump_num > 0:
                for fid in priority_facility_ids:
                    facility_pump_targets[fid] = exact_pump_num

        # 2. Intent Detection
        intent = self._detect_intent(cmd_lower)

        # 3. Extract Specific Entities
        priority_orders = self._extract_order_ids(user_command)
        if orders_db:
            db_order_matches = match_orders_in_command(user_command, orders_db)
            priority_orders = list(dict.fromkeys(priority_orders + db_order_matches))

        priority_criteria = self._extract_priority_criteria(cmd_lower)
        if not priority_orders and priority_criteria == "MED_HOSPITAL":
            priority_orders.append("ORD_MED_HOSP_Q7")

        deadlines = self._extract_deadlines(cmd_lower, priority_orders)
        wading_depth = self._extract_wading_depth(cmd_lower)
        budget_vnd = self._extract_budget(cmd_lower)
        hold_policy = bool(re.search(r"(dừng chờ|chờ nước rút|tạm dừng|hold and wait|tránh đỉnh triều)", cmd_lower))
        rainfall_mm = self._extract_rainfall(cmd_lower)
        tide_m = self._extract_tide(cmd_lower)

        # Auto-route to EMERGENCY_RESOURCE_ALLOCATION when user explicitly targets or excludes a Facility/KCX/KCN/Kho
        if (priority_facility_ids or excluded_facility_ids) and intent == DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE:
            explicit_order_focus = bool(re.search(r"(đơn hàng|giao đơn|giao hàng|ord_|dh_)", cmd_lower))
            if not explicit_order_focus:
                intent = DirectiveIntent.EMERGENCY_RESOURCE_ALLOCATION

        allocate_all_to_priority = bool(priority_facility_ids) and not bool(excluded_facility_ids) and bool(
            re.search(
                r"(toàn bộ máy bơm|tất cả máy bơm|dồn toàn bộ|dồn hết|tập trung toàn bộ|tập trung hết|100%\s*máy bơm|duy nhất|chỉ mỗi|hết máy bơm)",
                cmd_lower,
            )
        )

        # Auto-route to SIMULATE_SCENARIO when user explicitly overrides rainfall or tide
        if (rainfall_mm is not None or tide_m is not None) and intent == DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE:
            intent = DirectiveIntent.SIMULATE_SCENARIO

        # 4. Budget routing according to intent
        overtime_budget = None
        mitigation_budget = None
        if budget_vnd is not None:
            if intent in (DirectiveIntent.EMERGENCY_RESOURCE_ALLOCATION, DirectiveIntent.SIMULATE_SCENARIO):
                mitigation_budget = budget_vnd
            else:
                overtime_budget = budget_vnd

        # 5. Generate Vietnamese Explanation
        explanation_parts = []
        if intent == DirectiveIntent.TRIGGER_EMERGENCY_HOLD:
            explanation_parts.append("Kích hoạt chế độ phòng vệ khẩn cấp cực đoan Hold & Protect: Khóa toàn bộ xe tải nhẹ tại bãi.")
        elif intent == DirectiveIntent.EMERGENCY_RESOURCE_ALLOCATION:
            explanation_parts.append("Điều phối nguồn lực khẩn cấp: Tối ưu phân bổ máy bơm di động và nhân sự bảo vệ kho bãi/KCX.")
        elif intent == DirectiveIntent.SIMULATE_SCENARIO:
            explanation_parts.append("Mô phỏng kịch bản What-If với các tham số khí tượng thủy văn tùy biến.")
        elif intent == DirectiveIntent.EVALUATE_ECONOMICS:
            explanation_parts.append("Đánh giá tổn thất kinh tế vi mô TEEL và lợi ích ròng NEB.")
        else:
            explanation_parts.append("Điều chỉnh kế hoạch điều vận logistics né ngập.")

        if excluded_facility_names:
            explanation_parts.append(
                f"Áp dụng ràng buộc cứng CẮT 0 MÁY BƠM (không phân bổ) cho: {', '.join(excluded_facility_names)}."
            )
        if priority_facility_names:
            if facility_pump_targets:
                t_val = next(iter(facility_pump_targets.values()))
                explanation_parts.append(
                    f"Chỉ định phân bổ mục tiêu {t_val} máy bơm cho: {', '.join(priority_facility_names)}."
                )
            elif allocate_all_to_priority:
                explanation_parts.append(
                    f"Dồn TOÀN BỘ máy bơm khả dụng bảo vệ độc quyền cho: {', '.join(priority_facility_names)} (các cơ sở khác = 0 bơm)."
                )
            else:
                explanation_parts.append(f"Ưu tiên bảo vệ cơ sở/KCX: {', '.join(priority_facility_names)}.")

        if priority_orders:
            explanation_parts.append(f"Ưu tiên xử lý đơn hàng: {', '.join(priority_orders)}.")
        elif priority_criteria:
            explanation_parts.append(f"Áp dụng tiêu chí ưu tiên: {priority_criteria}.")

        if deadlines:
            dl_strs = [f"{d.order_id} trước {int(d.deadline_hour)}h{int((d.deadline_hour % 1) * 60):02d}" for d in deadlines]
            explanation_parts.append(f"Cập nhật hạn chót giao hàng: {', '.join(dl_strs)}.")

        if wading_depth is not None:
            explanation_parts.append(f"Khóa tuyến đường ngập sâu trên {wading_depth:.1f} cm.")

        if rainfall_mm is not None:
            explanation_parts.append(f"Ghi đè lượng mưa mô phỏng: {rainfall_mm:.1f} mm.")
        if tide_m is not None:
            explanation_parts.append(f"Ghi đè đỉnh triều mô phỏng: +{tide_m:.2f} m.")

        if overtime_budget is not None:
            explanation_parts.append(f"Trần ngân sách vận hành làm thêm giờ: {overtime_budget:,} VNĐ.")
        if mitigation_budget is not None:
            explanation_parts.append(f"Trần ngân sách can thiệp máy bơm/ứng cứu: {mitigation_budget:,} VNĐ.")

        if hold_policy:
            explanation_parts.append("Bật chính sách dừng chờ nước rút nếu phát hiện ngập sâu trên lộ trình.")

        explanation = " ".join(explanation_parts)

        # 6. Build Structured Request Payload for Dispatching
        payload: Dict[str, Any] = {
            "scenario_id": scenario_id or "SCENARIO_Q7_PEAK_FLOOD",
            "actor_role": actor_role,
        }
        if intent == DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE:
            payload["route_params"] = {
                "scenario_id": scenario_id or "SCENARIO_Q7_PEAK_FLOOD",
                "max_allowable_wading_depth_cm": wading_depth or 35.0,
                "overtime_budget_cap_vnd": overtime_budget or 10000000,
                "force_contingency": False,
                "priority_order_ids": priority_orders,
                "strategy_preference": "HOLD_AND_WAIT" if hold_policy else "DYNAMIC_REROUTE",
            }
        elif intent == DirectiveIntent.EMERGENCY_RESOURCE_ALLOCATION:
            payload["resource_params"] = {
                "scenario_id": scenario_id or "SCENARIO_Q7_PEAK_FLOOD",
                "mitigation_budget_cap_vnd": mitigation_budget or 10000000,
                "priority_facility_ids": priority_facility_ids,
                "excluded_facility_ids": excluded_facility_ids,
                "facility_pump_targets": facility_pump_targets,
                "allocate_all_to_priority": allocate_all_to_priority,
            }
        elif intent == DirectiveIntent.TRIGGER_EMERGENCY_HOLD:
            payload["force_contingency"] = True
        elif intent == DirectiveIntent.SIMULATE_SCENARIO:
            payload["simulation_params"] = {
                "rainfall_accum_3h_mm": rainfall_mm,
                "peak_tide_level_m": tide_m,
                "mitigation_budget_cap_vnd": mitigation_budget,
            }

        return CompiledDirectiveData(
            intent=intent,
            priority_order_ids=priority_orders,
            priority_facility_ids=priority_facility_ids,
            priority_facility_names=priority_facility_names,
            excluded_facility_ids=excluded_facility_ids,
            excluded_facility_names=excluded_facility_names,
            facility_pump_targets=facility_pump_targets,
            allocate_all_to_priority=allocate_all_to_priority,
            priority_criteria=priority_criteria,
            deadline_overrides=deadlines,
            max_allowable_wading_depth_cm=wading_depth,
            overtime_budget_cap_vnd=overtime_budget,
            mitigation_budget_cap_vnd=mitigation_budget,
            hold_policy_if_flooded=hold_policy,
            rainfall_override_mm=rainfall_mm,
            tide_override_m=tide_m,
            guardrails_passed=True,
            guardrail_warnings=warnings,
            explanation=explanation,
            structured_request_payload=payload,
        )

    def _detect_intent(self, text: str) -> DirectiveIntent:
        if re.search(r"(khẩn cấp|hold and protect|khóa xe|ngừng xuất bến|bất khả kháng|force majeure|ngập sâu cực đoan)", text):
            return DirectiveIntent.TRIGGER_EMERGENCY_HOLD
        if re.search(r"(máy bơm|phân bổ bơm|ứng cứu kho|bảo vệ kho|bảo vệ kcx|bảo vệ kcn|trạm xung yếu|nhân sự ứng cứu)", text):
            return DirectiveIntent.EMERGENCY_RESOURCE_ALLOCATION
        if re.search(r"(kịch bản|mô phỏng|giả lập|what-if|thay đổi lượng mưa|thử nghiệm kịch bản)", text):
            return DirectiveIntent.SIMULATE_SCENARIO
        if re.search(r"(tính teel|tính toán tổn thất|sổ cái kinh tế|lợi ích ròng|tính neb|tính roi)", text):
            return DirectiveIntent.EVALUATE_ECONOMICS
        return DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE

    def _extract_order_ids(self, text: str) -> List[str]:
        matches = re.findall(r"\b(ORD_[A-Za-z0-9_]+|DH_\d+)\b", text, re.IGNORECASE)
        return list(dict.fromkeys([m.upper() for m in matches]))

    def _extract_priority_criteria(self, text: str) -> Optional[str]:
        if re.search(r"(giá trị cao|đơn đắt tiền|đơn vip|trọng điểm)", text):
            return "HIGH_VALUE"
        if re.search(r"(bệnh viện|y tế|thuốc|cứu thương|bệnh nhân|dược phẩm)", text):
            return "MED_HOSPITAL"
        if re.search(r"(tươi sống|đông lạnh|dễ hỏng|thực phẩm)", text):
            return "PERISHABLE"
        return None

    def _extract_deadlines(self, text: str, orders: List[str]) -> List[DeadlineOverride]:
        deadlines: List[DeadlineOverride] = []
        m = re.search(r"(?:trước|hạn chót|xong lúc|hoàn thành trước)\s*(\d{1,2})(?:h|:|\s*giờ\s*)(\d{2})?", text)
        if m:
            hour = float(m.group(1))
            minute = float(m.group(2)) if m.group(2) else 0.0
            dec_hour = round(hour + minute / 60.0, 2)
            target_order = orders[0] if orders else "ORD_MED_HOSP_Q7"
            deadlines.append(DeadlineOverride(order_id=target_order, deadline_hour=dec_hour))
        return deadlines

    def _extract_wading_depth(self, text: str) -> Optional[float]:
        m = re.search(r"(?:ngập|nước|lội nước)[^\d\n]{0,35}?(\d+(?:\.\d+)?)\s*(cm|centimet|m|mét)?", text)
        if m:
            val = float(m.group(1))
            unit = (m.group(2) or "cm").lower()
            if unit in ("m", "mét"):
                val = val * 100.0
            return round(val, 1)
        return None

    def _extract_budget(self, text: str) -> Optional[int]:
        m = re.search(r"(?:ngân sách|chi phí|kinh phí|tiền)[^\d\n]{0,50}?(\d+(?:\.\d+)?)\s*(triệu|tr|chai|nghìn|k|tỷ|đồng|vnd)?", text)
        if m:
            val = float(m.group(1))
            unit = (m.group(2) or "").lower()
            multiplier = 1
            if unit in ("triệu", "tr", "chai"):
                multiplier = 1_000_000
            elif unit in ("nghìn", "k"):
                multiplier = 1_000
            elif unit in ("tỷ",):
                multiplier = 1_000_000_000
            elif val < 1000:
                multiplier = 1_000_000
            return int(round(val * multiplier))
        return None

    def _extract_rainfall(self, text: str) -> Optional[float]:
        m = re.search(r"mưa\s*(?:lớn|tích lũy|đạt|là)?\s*(\d+(?:\.\d+)?)\s*mm", text)
        if m:
            return float(m.group(1))
        return None

    def _extract_tide(self, text: str) -> Optional[float]:
        m = re.search(r"triều\s*(?:cường|đỉnh|đạt|là)?\s*\+?(\d+(?:\.\d+)?)\s*m\b", text)
        if m:
            return float(m.group(1))
        return None
