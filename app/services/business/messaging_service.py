# -*- coding: utf-8 -*-
"""
Two-Way Hybrid Messaging Service (FEC 3.0).

Connects:
1. Enterprise & Factory Managers (/enterprise) <-> Tenant-Isolated AI Copilot + Human Command Center (/dashboard)
2. Citizens & Drivers (/sos) <-> Rescue Station / Command Center (/dashboard)
"""

import json
import re
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.schema import (
    EnterpriseTenant,
    Facility,
    FleetVehicle,
    LogisticsOrder,
    PlatformMessage,
    SosIncident,
)
from app.schemas.business import ChatMessageCreateRequest, EnterpriseOptimizeRequest
from app.services.business.enterprise_portal_service import EnterprisePortalService
from app.services.business.tier_policy_engine import TierPolicyEngine


class HybridMessagingService:
    """Manages real-time bidirectional threads with strict multi-tenant data isolation."""

    def __init__(self, db: Session):
        self.db = db

    def list_messages(
        self,
        channel_type: Optional[str] = None,
        tenant_id: Optional[str] = None,
        incident_code: Optional[str] = None,
        limit: int = 60,
    ) -> List[Dict[str, Any]]:
        stmt = select(PlatformMessage)
        if channel_type:
            stmt = stmt.where(PlatformMessage.channel_type == channel_type)
        if tenant_id:
            stmt = stmt.where(PlatformMessage.tenant_id == tenant_id)
        if incident_code:
            stmt = stmt.where(PlatformMessage.incident_code == incident_code.strip().upper())

        rows = list(self.db.scalars(stmt.order_by(desc(PlatformMessage.created_at)).limit(limit)).all())
        rows.reverse()

        tenant_names = {
            t.id: t.company_name for t in self.db.scalars(select(EnterpriseTenant)).all()
        }
        return [
            {
                "id": m.id,
                "channel_type": m.channel_type,
                "tenant_id": m.tenant_id,
                "tenant_name": tenant_names.get(m.tenant_id or ""),
                "incident_code": m.incident_code,
                "sender_role": m.sender_role,
                "sender_name": m.sender_name,
                "message_text": m.message_text,
                "metadata": json.loads(m.metadata_json) if m.metadata_json else None,
                "is_read_by_command": bool(getattr(m, "is_read_by_command", False)),
                "created_at": m.created_at.isoformat() if m.created_at else "",
            }
            for m in rows
        ]

    def send_message(self, req: ChatMessageCreateRequest) -> Dict[str, Any]:
        clean_inc = req.incident_code.strip().upper() if req.incident_code else None
        is_cmd_sender = req.sender_role in ("COMMAND_CENTER", "AI_SYSTEM")
        user_msg = PlatformMessage(
            channel_type=req.channel_type,
            tenant_id=req.tenant_id,
            incident_code=clean_inc,
            sender_role=req.sender_role,
            sender_name=req.sender_name.strip(),
            message_text=req.message_text.strip(),
            is_read_by_command=is_cmd_sender,
        )
        self.db.add(user_msg)
        if req.tenant_id:
            t_obj = self.db.get(EnterpriseTenant, req.tenant_id)
            if t_obj:
                if req.sender_role == "COMMAND_CENTER":
                    if t_obj.conversation_status == "OPEN":
                        t_obj.conversation_status = "IN_PROGRESS"
                    for prev_m in self.db.scalars(
                        select(PlatformMessage).where(
                            PlatformMessage.tenant_id == req.tenant_id,
                            PlatformMessage.sender_role == "ENTERPRISE",
                            PlatformMessage.is_read_by_command.is_(False),
                        )
                    ).all():
                        prev_m.is_read_by_command = True
                elif req.sender_role == "ENTERPRISE" and t_obj.conversation_status == "RESOLVED":
                    t_obj.conversation_status = "OPEN"
        self.db.commit()
        self.db.refresh(user_msg)

        ai_msg_obj: Optional[PlatformMessage] = None

        # Trigger instant grounded AI Copilot response for Enterprise or Citizen messages
        if req.trigger_ai_copilot and req.sender_role in ("ENTERPRISE", "CITIZEN"):
            if req.tenant_id:
                ai_reply, meta = self._generate_tenant_isolated_ai_reply(req.tenant_id, req.message_text)
            elif clean_inc:
                ai_reply, meta = self._generate_sos_tracking_ai_reply(clean_inc, req.message_text)
            else:
                ai_reply = (
                    "Hệ thống FEC 3.0 đã ghi nhận tin nhắn của bạn và chuyển tiếp trực tiếp tới Bàn trực Chỉ huy Cứu hộ!"
                )
                meta = {"routed_to_command": True}

            ai_msg_obj = PlatformMessage(
                channel_type=req.channel_type,
                tenant_id=req.tenant_id,
                incident_code=clean_inc,
                sender_role="AI_SYSTEM",
                sender_name="Trợ lý AI FEC 3.0 (Đã chuyển Chỉ huy)",
                message_text=ai_reply,
                metadata_json=json.dumps(meta, ensure_ascii=False) if meta else None,
            )
            self.db.add(ai_msg_obj)
            self.db.commit()
            self.db.refresh(ai_msg_obj)

        from app.services.realtime_event_bus import event_bus
        event_bus.publish(
            "CHAT_MESSAGE",
            {
                "channel_type": req.channel_type,
                "tenant_id": req.tenant_id,
                "incident_code": clean_inc,
                "sender_role": req.sender_role,
                "sender_name": user_msg.sender_name,
            },
        )

        return {
            "status": "SUCCESS",
            "sent_message": {
                "id": user_msg.id,
                "sender_role": user_msg.sender_role,
                "sender_name": user_msg.sender_name,
                "message_text": user_msg.message_text,
                "created_at": user_msg.created_at.isoformat(),
            },
            "ai_auto_reply": (
                {
                    "id": ai_msg_obj.id,
                    "sender_role": ai_msg_obj.sender_role,
                    "sender_name": ai_msg_obj.sender_name,
                    "message_text": ai_msg_obj.message_text,
                    "created_at": ai_msg_obj.created_at.isoformat(),
                }
                if ai_msg_obj
                else None
            ),
            "thread": self.list_messages(
                channel_type=req.channel_type,
                tenant_id=req.tenant_id,
                incident_code=clean_inc,
                limit=40,
            ),
        }

    def _generate_tenant_isolated_ai_reply(self, tenant_id: str, text: str) -> tuple[str, Dict[str, Any]]:
        """Generate strict tenant-isolated AI response & execute live optimization if requested."""
        portal = EnterprisePortalService(self.db)
        tenant = self.db.get(EnterpriseTenant, tenant_id)
        if not tenant:
            return "Đã chuyển yêu cầu của bạn đến Trung tâm Chỉ huy.", {}

        lower = text.lower()
        rain_match = re.search(r"mưa\s*(\d+(?:\.\d+)?)\s*mm", lower)
        tide_match = re.search(r"triều\s*\+?(\d+(?:\.\d+)?)\s*m", lower)

        # Check if user asks to run optimization / what-if simulation
        if rain_match or tide_match or any(k in lower for k in ("tối ưu", "điều phối", "chạy lại", "mô phỏng", "kế hoạch")):
            rain_v = float(rain_match.group(1)) if rain_match else None
            tide_v = float(tide_match.group(1)) if tide_match else None
            opt = portal.run_tenant_optimization(
                tenant_id,
                EnterpriseOptimizeRequest(rainfall_mm=rain_v, tide_level_m=tide_v),
            )
            eco = opt["economics"]
            rt = opt["routing"]
            rs = opt["resources"]
            reply = (
                f"✅ Đã chạy điều phối OR-Tools riêng cho {tenant.company_name} "
                f"(Mưa {opt['rainfall_mm']:.0f}mm • Triều +{opt['tide_level_m']:.2f}m):\n"
                f"• Đội xe: Điều phối {rt['total_vehicles_assigned']} xe phục vụ {rt['total_orders_serviced']} đơn hàng (0 xe thủy kích).\n"
                f"• Phòng vệ Kho/Nhà máy: Cấp {rs['total_pumps_deployed']} máy bơm lưu động.\n"
                f"• Hiệu quả kinh tế: Giảm tổn thất từ {eco['baseline_teel_vnd']:,}đ xuống {eco['optimized_teel_vnd']:,}đ "
                f"(Lợi ích ròng NEB: +{eco['net_economic_benefit_vnd']:,} VNĐ • ROI {eco['roi_multiplier']}).\n"
                f"• Tin nhắn cũng đã được đồng bộ tới Bàn trực Trung tâm Chỉ huy!"
            )
            return reply, {"action_executed": "TENANT_OPTIMIZE", "scenario_id": opt["scenario_id"]}

        # Strictly isolated QA from this tenant's own DB entities
        facs = list(self.db.scalars(select(Facility).where(Facility.tenant_id == tenant.id)).all())
        vehs = list(self.db.scalars(select(FleetVehicle).where(FleetVehicle.tenant_id == tenant.id)).all())
        ords = list(self.db.scalars(select(LogisticsOrder).where(LogisticsOrder.tenant_id == tenant.id)).all())
        spec = TierPolicyEngine.get_enterprise_spec(tenant.subscription_tier)
        ins = TierPolicyEngine.compute_insurance_benefit(tenant)
        opt = portal.run_tenant_optimization(tenant.id)
        eco = opt["economics"]

        if any(k in lower for k in ("gói", "nâng cấp", "bảo hiểm", "ultra", "pro", "plus", "quyền lợi")):
            reply = (
                f"📊 Thông tin gói thuê bao của {tenant.company_name}:\n"
                f"• Gói hiện tại: {spec['short_label']} ({tenant.monthly_fee_vnd:,} VNĐ/tháng).\n"
                f"• Hạn mức sử dụng: {len(facs)}/{spec['max_facilities']} Kho & Nhà máy • {len(vehs)}/{spec['max_vehicles']} Xe tải.\n"
                f"• Ước tính giảm phí Bảo hiểm tài sản (Chứng chỉ SHA-256): -{ins['estimated_annual_rebate_vnd']:,} VNĐ/năm ({ins['rebate_percent']}%).\n"
                f"• Chia sẻ máy bơm Mutual-Aid: {'Đang BẬT (Hưởng 88%–92% phí ca ứng cứu)' if tenant.mutual_aid_enabled else 'Đang TẮT'}."
            )
            return reply, {"mode": "TENANT_TIER_QA"}

        fac_names = ", ".join(f"{f.name} (tồn kho {f.inventory_value_vnd:,}đ)" for f in facs[:4]) or "Chưa có cơ sở"
        reply = (
            f"📡 Báo cáo trực tuyến riêng cho {tenant.company_name} ({spec['short_label']}):\n"
            f"• Tài sản đã đồng bộ Data Center: {len(facs)} cơ sở ({fac_names}), {len(vehs)} xe vận tải, {len(ords)} đơn hàng.\n"
            f"• Bảo vệ kinh tế ca trực hiện tại: Tránh thiệt hại {eco['gross_avoided_loss_vnd']:,} VNĐ (NEB +{eco['net_economic_benefit_vnd']:,} VNĐ).\n"
            f"• Yêu cầu của bạn đã được chuyển tới Chỉ huy trưởng Trung tâm Cứu hộ để hỗ trợ trực tiếp nếu cần điều xe kéo/máy bơm!"
        )
        return reply, {"mode": "TENANT_STATUS_QA"}

    def _generate_sos_tracking_ai_reply(self, incident_code: str, text: str) -> tuple[str, Dict[str, Any]]:
        inc = self.db.scalar(select(SosIncident).where(SosIncident.incident_code == incident_code))
        if not inc:
            return f"Đã chuyển tin nhắn của bạn đến Tổng đài Cứu hộ FEC (Mã tham chiếu: {incident_code}).", {}
        eta_str = f"{inc.eta_minutes:.1f} phút" if inc.eta_minutes else "đang tính toán"
        status_map = {
            "PENDING": "Đang điều phối trạm gần nhất",
            "DISPATCHED": f"Đội cứu hộ đang trên đường đến (ETA ~ {eta_str})",
            "RESOLVED": "Đã hoàn tất ứng cứu",
        }
        st_txt = status_map.get(inc.status, inc.status)
        reply = (
            f"🚨 [Tổng đài FEC 3.0 • Mã {inc.incident_code}] Trạng thái: {st_txt}. "
            f"Ghi chú hiện trường của bạn đã được ghim trực tiếp lên màn hình của Đội cứu hộ và Chỉ huy trưởng!"
        )
        return reply, {"incident_code": incident_code, "status": inc.status}
