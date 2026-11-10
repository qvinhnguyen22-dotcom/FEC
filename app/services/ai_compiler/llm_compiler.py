# -*- coding: utf-8 -*-
"""Google Gemini LLM Semantic Compiler with Tool Calling / Structured Outputs and Strict Pydantic Guardrails."""

import json
import logging
import os
import time
from typing import Optional, Dict, Any
import httpx

from app.schemas.ai import (
    DirectiveIntent,
    DeadlineOverride,
    CompiledDirectiveData,
)
from app.services.ai_compiler.compiler_interface import BaseSemanticCompiler

logger = logging.getLogger("fec.ai_compiler.gemini")

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent"

SYSTEM_PROMPT = """Bạn là Semantic AI Compiler cho hệ thống điều hành logistics né ngập FEC (Flood Economic Commander).
Nhiệm vụ của bạn là phân tích khẩu lệnh tiếng Việt của người chỉ huy (Dispatcher/CFO) và trích xuất thành JSON có cấu trúc chính xác theo schema sau:

{
  "intent": "LOGISTICS_DISPATCH_OVERRIDE" | "EMERGENCY_RESOURCE_ALLOCATION" | "TRIGGER_EMERGENCY_HOLD" | "SIMULATE_SCENARIO" | "EVALUATE_ECONOMICS",
  "priority_order_ids": ["ORD_MED_HOSP_Q7", ...],
  "priority_criteria": "HIGH_VALUE" | "MED_HOSPITAL" | "PERISHABLE" | null,
  "deadline_overrides": [{"order_id": "ORD_xxx", "deadline_hour": 16.5}],
  "max_allowable_wading_depth_cm": 25.0 | null,
  "overtime_budget_cap_vnd": 5000000 | null,
  "mitigation_budget_cap_vnd": 10000000 | null,
  "hold_policy_if_flooded": true | false,
  "rainfall_override_mm": 85.0 | null,
  "tide_override_m": 1.68 | null,
  "explanation": "Tóm tắt ngắn gọn bằng tiếng Việt dễ hiểu về ý định và các ràng buộc được áp dụng."
}

QUY TẮC BẮT BUỘC:
1. Chỉ trả về duy nhất chuỗi JSON hợp lệ. Không kèm markdown block, không giải thích ngoài JSON.
2. Quy đổi đơn vị: 16h30 = 16.5; 5 triệu = 5000000; 25cm = 25.0.
3. Tuyệt đối không tự bịa đặt các thông tin người dùng không đề cập.
"""


class GeminiLLMCompiler(BaseSemanticCompiler):
    """
    Compiler using Google Gemini 1.5 Flash via REST API with timeouts,
    controlled retries, and strict schema validation.
    """

    def __init__(self, api_key: Optional[str] = None, timeout_seconds: float = 5.0, max_retries: int = 2):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def is_available(self) -> bool:
        return bool(self.api_key)

    def compile_directive(
        self,
        user_command: str,
        scenario_id: Optional[str] = None,
        actor_role: str = "ROLE_DISPATCHER",
    ) -> CompiledDirectiveData:
        if not self.is_available():
            raise RuntimeError("Gemini API key is not configured in environment variables.")

        url = f"{GEMINI_API_URL}?key={self.api_key}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": f"Bối cảnh kịch bản: {scenario_id or 'Q7_PEAK_FLOOD'}, Vai trò người ra lệnh: {actor_role}"},
                        {"text": f"Khẩu lệnh chỉ huy tiếng Việt: \"{user_command}\""}
                    ]
                }
            ],
            "systemInstruction": {
                "parts": [{"text": SYSTEM_PROMPT}]
            },
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json"
            }
        }

        last_error = None
        for attempt in range(1, self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    response = client.post(url, json=payload)
                    response.raise_for_status()
                    data = response.json()

                    # Extract text content from Gemini response
                    candidates = data.get("candidates", [])
                    if not candidates:
                        raise ValueError("Gemini returned empty candidate list.")

                    raw_text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                    clean_json = raw_text.strip()
                    if clean_json.startswith("```json"):
                        clean_json = clean_json[7:]
                    if clean_json.endswith("```"):
                        clean_json = clean_json[:-3]
                    clean_json = clean_json.strip()

                    parsed = json.loads(clean_json)

                    # Validate through Pydantic guardrail
                    deadlines = []
                    for dl in parsed.get("deadline_overrides", []):
                        deadlines.append(DeadlineOverride(order_id=dl["order_id"], deadline_hour=float(dl["deadline_hour"])))

                    structured_payload = {
                        "scenario_id": scenario_id or "SCENARIO_Q7_PEAK_FLOOD",
                        "actor_role": actor_role,
                        "route_params": {
                            "scenario_id": scenario_id or "SCENARIO_Q7_PEAK_FLOOD",
                            "max_allowable_wading_depth_cm": parsed.get("max_allowable_wading_depth_cm") or 35.0,
                            "overtime_budget_cap_vnd": parsed.get("overtime_budget_cap_vnd") or 10000000,
                            "priority_order_ids": parsed.get("priority_order_ids", []),
                        }
                    }

                    return CompiledDirectiveData(
                        intent=DirectiveIntent(parsed.get("intent", DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE.value)),
                        priority_order_ids=parsed.get("priority_order_ids", []),
                        priority_criteria=parsed.get("priority_criteria"),
                        deadline_overrides=deadlines,
                        max_allowable_wading_depth_cm=parsed.get("max_allowable_wading_depth_cm"),
                        overtime_budget_cap_vnd=parsed.get("overtime_budget_cap_vnd"),
                        mitigation_budget_cap_vnd=parsed.get("mitigation_budget_cap_vnd"),
                        hold_policy_if_flooded=parsed.get("hold_policy_if_flooded", False),
                        rainfall_override_mm=parsed.get("rainfall_override_mm"),
                        tide_override_m=parsed.get("tide_override_m"),
                        guardrails_passed=True,
                        guardrail_warnings=[],
                        explanation=parsed.get("explanation", "Biên dịch thành công qua mô hình ngôn ngữ lớn."),
                        structured_request_payload=structured_payload,
                    )
            except Exception as e:
                last_error = e
                logger.warning(f"Gemini API attempt {attempt}/{self.max_retries} failed: {e}")
                time.sleep(0.5 * attempt)

        raise RuntimeError(f"All {self.max_retries} attempts to call Gemini API failed: {last_error}")
