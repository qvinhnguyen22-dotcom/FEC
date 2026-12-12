# -*- coding: utf-8 -*-
"""
Tier Policy Engine (FEC 3.0) — Single Source of Truth for B2C & B2B PLUS / PRO / ULTRA Tiers.

Enforces:
- Quota gates on Warehouses/Factories & Fleet Vehicles per Enterprise Tenant
- Forecast horizon & MILP optimization capabilities per tier
- Insurance Rebate Certification math (SHA-256 Audited Resilience Score)
- Mutual-Aid B2B Supply Station synchronization into EmergencyStation table
"""

from typing import Any, Dict, List, Optional
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.schema import (
    ConsumerMembership,
    EmergencyStation,
    EnterpriseTenant,
    Facility,
    FleetVehicle,
)


CONSUMER_TIER_SPECS: Dict[str, Dict[str, Any]] = {
    "FREE": {
        "code": "FREE",
        "name": "FEC Cơ Bản (Free)",
        "monthly_fee_vnd": 0,
        "discount_rate": 0.0,
        "waive_depth_surge": False,
        "annual_free_vouchers": 0,
        "priority_delta": 0,
        "micro_insurance_cover_vnd": 0,
        "badge": "FREE • CỘNG ĐỒNG",
        "highlights": [
            "Cứu hộ Sinh mạng Ưu tiên #1 (Miễn phí 0đ)",
            "Đặt cứu hộ xe / bơm ngập giá chuẩn niêm yết",
            "Xem bản đồ ngập lụt cộng đồng",
        ],
    },
    "PLUS": {
        "code": "PLUS",
        "name": "FEC PLUS",
        "monthly_fee_vnd": 29000,
        "discount_rate": 0.15,
        "waive_depth_surge": True,
        "annual_free_vouchers": 0,
        "priority_delta": 400,
        "micro_insurance_cover_vnd": 0,
        "badge": "PLUS • KHÓA GIÁ",
        "highlights": [
            "Khóa trần giá (Miễn 100% phụ phí ngập sâu)",
            "Giảm 15% phí cứu hộ xe máy / ô tô",
            "Cảnh báo lộ trình đi làm trước 60 phút",
        ],
    },
    "PRO": {
        "code": "PRO",
        "name": "FEC PRO",
        "monthly_fee_vnd": 99000,
        "discount_rate": 0.25,
        "waive_depth_surge": True,
        "annual_free_vouchers": 0,
        "priority_delta": 900,
        "micro_insurance_cover_vnd": 2000000,
        "badge": "PRO • FAST-TRACK",
        "highlights": [
            "Fast-Track Matching (Ghép trạm đón đầu gần nhất)",
            "Khóa trần giá + Giảm 25% phí cẩu kéo & bơm",
            "AI dẫn đường né thủy kích theo độ cao gầm xe",
        ],
    },
    "ULTRA": {
        "code": "ULTRA",
        "name": "FEC ULTRA VIP",
        "monthly_fee_vnd": 249000,
        "discount_rate": 0.35,
        "waive_depth_surge": True,
        "annual_free_vouchers": 2,
        "priority_delta": 1800,
        "micro_insurance_cover_vnd": 5000000,
        "badge": "ULTRA • BẢO CHỨNG TOÀN DIỆN",
        "highlights": [
            "Miễn phí 2 lượt cứu hộ xe / bơm ngập (<10km)/năm",
            "Giảm 35% các lượt tiếp theo + Ưu tiên Tài sản Tối cao",
            "Đồng chi trả bảo hiểm vi mô 5.000.000đ nếu thủy kích",
        ],
    },
}


ENTERPRISE_TIER_SPECS: Dict[str, Dict[str, Any]] = {
    "ENT_PLUS": {
        "code": "ENT_PLUS",
        "short_label": "ENTERPRISE PLUS",
        "monthly_fee_vnd": 3900000,
        "max_facilities": 2,
        "max_vehicles": 15,
        "max_horizon_min": 60,
        "milp_pump_enabled": False,
        "exception_handling_enabled": True,
        "exception_billing_mode": "PAY_PER_USE",
        "exception_per_use_fee_vnd": 1500000,
        "exception_sla_minutes": 30,
        "exception_sla_label": "Gửi Ngoại lệ theo lượt: 1.500.000đ/lượt (SLA ≤ 30p) — Nâng PRO để miễn phí",
        "mutual_aid_allowed": False,
        "b2b_rescue_discount_rate": 0.05,
        "b2b_free_vouchers": 0,
        "insurance_rebate_pct": 5.0,
        "priority_delta": 500,
        "b2b2c_seats": 15,
        "b2b2c_seat_tier": "PLUS",
        "sla_target_minutes": 30,
        "features": [
            "Tối đa 2 Kho/Xưởng & 15 Xe tải",
            "Nhận lộ trình OR-Tools VRPTW-F tự động hàng ngày",
            "Xử lý Ngoại lệ theo lượt (1.500.000đ/lượt • SLA ≤ 30p)",
            "Cứu người SOS luôn 0đ • Giảm 5% cứu hộ B2B + 15 gói PLUS",
        ],
    },
    "ENT_PRO": {
        "code": "ENT_PRO",
        "short_label": "ENTERPRISE PRO",
        "monthly_fee_vnd": 11900000,
        "max_facilities": 8,
        "max_vehicles": 50,
        "max_horizon_min": 180,
        "milp_pump_enabled": True,
        "exception_handling_enabled": True,
        "exception_billing_mode": "INCLUDED_SLA",
        "exception_per_use_fee_vnd": 0,
        "exception_sla_minutes": 15,
        "exception_sla_label": "Can thiệp Ưu tiên miễn phí trong gói (SLA ≤ 15 phút)",
        "mutual_aid_allowed": True,
        "b2b_rescue_discount_rate": 0.15,
        "b2b_free_vouchers": 0,
        "insurance_rebate_pct": 15.0,
        "priority_delta": 1100,
        "b2b2c_seats": 50,
        "b2b2c_seat_tier": "PRO",
        "sla_target_minutes": 15,
        "features": [
            "Tối đa 8 Kho/Nhà máy & 50 Xe tải",
            "Miễn phí Can thiệp Ngoại lệ có cam kết SLA ≤ 15 phút",
            "LightGBM 180p + MILP Máy bơm + Giảm ~15% phí Bảo hiểm",
            "Giảm 15% cứu hộ công nghiệp + Tặng 50 gói B2C PRO",
        ],
    },
    "ENT_ULTRA": {
        "code": "ENT_ULTRA",
        "short_label": "ENTERPRISE ULTRA",
        "monthly_fee_vnd": 29900000,
        "max_facilities": 9999,
        "max_vehicles": 9999,
        "max_horizon_min": 180,
        "milp_pump_enabled": True,
        "exception_handling_enabled": True,
        "exception_billing_mode": "INCLUDED_VIP_SLA",
        "exception_per_use_fee_vnd": 0,
        "exception_sla_minutes": 5,
        "exception_sla_label": "Can thiệp Ưu tiên VIP Ghim Đỏ (0đ/lượt • SLA ≤ 5 phút)",
        "mutual_aid_allowed": True,
        "b2b_rescue_discount_rate": 0.25,
        "b2b_free_vouchers": 2,
        "insurance_rebate_pct": 20.0,
        "priority_delta": 1800,
        "b2b2c_seats": 200,
        "b2b2c_seat_tier": "ULTRA",
        "sla_target_minutes": 5,
        "features": [
            "Không giới hạn Kho, Nhà máy KCX & Đội xe",
            "Miễn phí Ngoại lệ VIP Ghim Đỏ (SLA ≤ 5p) + 2 Voucher 0đ",
            "Cho thuê chéo Máy bơm / Xe kéo (Nhận 88%–92% doanh thu)",
            "Giảm ~20% phí Bảo hiểm + Tặng 200 gói PRO/ULTRA nhân sự",
        ],
    },
}


class TierPolicyEngine:
    """Evaluates quotas, entitlements, insurance rebates, and Mutual-Aid station syncing."""

    @staticmethod
    def get_consumer_spec(tier_code: Optional[str]) -> Dict[str, Any]:
        code = (tier_code or "FREE").strip().upper()
        return CONSUMER_TIER_SPECS.get(code, CONSUMER_TIER_SPECS["FREE"])

    @staticmethod
    def get_enterprise_spec(tier_code: Optional[str]) -> Dict[str, Any]:
        code = (tier_code or "ENT_PRO").strip().upper()
        return ENTERPRISE_TIER_SPECS.get(code, ENTERPRISE_TIER_SPECS["ENT_PRO"])

    @classmethod
    def compute_insurance_benefit(cls, tenant: EnterpriseTenant) -> Dict[str, Any]:
        spec = cls.get_enterprise_spec(tenant.subscription_tier)
        rebate_pct = float(spec["insurance_rebate_pct"])
        annual_premium = int(tenant.annual_insurance_premium_vnd or 0)
        annual_rebate_vnd = int(round(annual_premium * (rebate_pct / 100.0)))
        annual_saas_cost_vnd = int(spec["monthly_fee_vnd"]) * 12
        net_self_funding_surplus_vnd = annual_rebate_vnd - annual_saas_cost_vnd
        return {
            "annual_insurance_premium_vnd": annual_premium,
            "rebate_percent": rebate_pct,
            "estimated_annual_rebate_vnd": annual_rebate_vnd,
            "annual_saas_subscription_vnd": annual_saas_cost_vnd,
            "net_insurance_arbitrage_vnd": net_self_funding_surplus_vnd,
            "is_net_cost_negative": net_self_funding_surplus_vnd >= 0,
            "certificate_standard": "FEC-SHA256-ISO31000-RESILIENCE",
        }

    @classmethod
    def check_enterprise_quota(
        cls,
        db: Session,
        tenant: EnterpriseTenant,
        add_facilities: int = 0,
        add_vehicles: int = 0,
    ) -> Dict[str, Any]:
        spec = cls.get_enterprise_spec(tenant.subscription_tier)
        curr_fac = db.scalar(select(func.count(Facility.id)).where(Facility.tenant_id == tenant.id)) or 0
        curr_veh = db.scalar(select(func.count(FleetVehicle.id)).where(FleetVehicle.tenant_id == tenant.id)) or 0

        max_fac = int(spec["max_facilities"])
        max_veh = int(spec["max_vehicles"])

        if curr_fac + add_facilities > max_fac:
            return {
                "allowed": False,
                "reason": (
                    f"Gói {spec['short_label']} giới hạn tối đa {max_fac} Kho/Nhà máy "
                    f"(hiện có {curr_fac}). Vui lòng nâng cấp lên gói cao hơn để mở rộng quy mô!"
                ),
                "current_facilities": curr_fac,
                "current_vehicles": curr_veh,
                "max_facilities": max_fac,
                "max_vehicles": max_veh,
            }

        if curr_veh + add_vehicles > max_veh:
            return {
                "allowed": False,
                "reason": (
                    f"Gói {spec['short_label']} giới hạn tối đa {max_veh} Xe vận tải "
                    f"(hiện có {curr_veh}, yêu cầu thêm {add_vehicles}). Vui lòng nâng cấp lên PRO/ULTRA!"
                ),
                "current_facilities": curr_fac,
                "current_vehicles": curr_veh,
                "max_facilities": max_fac,
                "max_vehicles": max_veh,
            }

        return {
            "allowed": True,
            "reason": "OK",
            "current_facilities": curr_fac,
            "current_vehicles": curr_veh,
            "max_facilities": max_fac,
            "max_vehicles": max_veh,
        }

    @classmethod
    def get_anchor_facility(cls, db: Session, tenant: EnterpriseTenant) -> Optional[Facility]:
        """Select the canonical anchor facility for a tenant, preferring facilities in its cluster."""
        facs: List[Facility] = list(
            db.scalars(select(Facility).where(Facility.tenant_id == tenant.id)).all()
        )
        if not facs and tenant.dataset_version_id:
            facs = list(
                db.scalars(
                    select(Facility).where(Facility.dataset_version_id == tenant.dataset_version_id)
                ).all()
            )
        if not facs:
            return None

        in_cluster = [f for f in facs if f.dataset_version_id == tenant.dataset_version_id] or facs
        cname = (tenant.company_name or "").lower()
        if "cát lái" in cname:
            for f in in_cluster:
                if "cát lái" in (f.name or "").lower():
                    return f
        elif "nidec" in cname or "tân thuận" in cname:
            for f in in_cluster:
                if "tân thuận" in (f.name or "").lower():
                    return f
        return in_cluster[0]

    @classmethod
    def sync_mutual_aid_station(cls, db: Session, tenant: EnterpriseTenant) -> Optional[EmergencyStation]:
        """
        Synchronize an Enterprise's idle mobile pumps & tow trucks into the cluster's
        EmergencyStation supply pool when Mutual-Aid is enabled on PRO / ULTRA tiers.
        """
        spec = cls.get_enterprise_spec(tenant.subscription_tier)
        existing_st = db.scalar(
            select(EmergencyStation).where(EmergencyStation.partner_tenant_id == tenant.id)
        )

        if not tenant.mutual_aid_enabled or not spec["mutual_aid_allowed"]:
            if existing_st:
                existing_st.mobile_pumps_count = 0
                existing_st.tow_trucks_count = 0
                existing_st.response_teams_count = 0
                db.commit()
            return None

        facs: List[Facility] = list(
            db.scalars(select(Facility).where(Facility.tenant_id == tenant.id)).all()
        )
        anchor_fac = cls.get_anchor_facility(db, tenant)
        anchor_lat = anchor_fac.lat if anchor_fac else 10.7550
        anchor_lng = anchor_fac.lng if anchor_fac else 106.7230
        default_pumps = sum(max(0, int(f.mobile_pumps_capacity or 0)) for f in facs) or 2

        pumps_shared = tenant.shared_pumps_count if (tenant.shared_pumps_count or 0) > 0 else min(4, default_pumps)
        tows_shared = tenant.shared_tow_trucks_count if (tenant.shared_tow_trucks_count or 0) > 0 else 1
        tenant.shared_pumps_count = pumps_shared
        tenant.shared_tow_trucks_count = tows_shared

        st_name = f"[MUTUAL-AID] {tenant.company_name}"
        if existing_st:
            existing_st.name = st_name[:128]
            existing_st.dataset_version_id = tenant.dataset_version_id
            existing_st.lat = anchor_lat
            existing_st.lng = anchor_lng
            existing_st.mobile_pumps_count = pumps_shared
            existing_st.tow_trucks_count = tows_shared
            existing_st.response_teams_count = 1
            existing_st.station_kind = "MUTUAL_AID_B2B"
            db.commit()
            db.refresh(existing_st)
            return existing_st

        new_st = EmergencyStation(
            dataset_version_id=tenant.dataset_version_id,
            partner_tenant_id=tenant.id,
            station_kind="MUTUAL_AID_B2B",
            name=st_name[:128],
            lat=anchor_lat,
            lng=anchor_lng,
            tow_trucks_count=tows_shared,
            mobile_pumps_count=pumps_shared,
            response_teams_count=1,
        )
        db.add(new_st)
        db.commit()
        db.refresh(new_st)
        return new_st

    @staticmethod
    def get_or_create_consumer_membership(db: Session, phone: str, name: str = "Khách hàng FEC") -> ConsumerMembership:
        clean_phone = (phone or "0900000000").strip()
        mem = db.scalar(select(ConsumerMembership).where(ConsumerMembership.phone_number == clean_phone))
        if not mem:
            mem = ConsumerMembership(
                phone_number=clean_phone,
                member_name=name or "Khách hàng FEC",
                vehicle_subtype="CAR",
                tier="FREE",
                monthly_fee_vnd=0,
                vouchers_remaining=0,
            )
            db.add(mem)
            db.commit()
            db.refresh(mem)
        return mem
