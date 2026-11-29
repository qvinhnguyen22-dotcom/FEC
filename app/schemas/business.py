# -*- coding: utf-8 -*-
"""Pydantic v2 Schemas for FEC 3.0 Tri-Sided Resilience Marketplace & Multi-Enterprise SaaS."""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ConsumerTier(str, Enum):
    FREE = "FREE"
    PLUS = "PLUS"
    PRO = "PRO"
    ULTRA = "ULTRA"


class EnterpriseTier(str, Enum):
    ENT_PLUS = "ENT_PLUS"
    ENT_PRO = "ENT_PRO"
    ENT_ULTRA = "ENT_ULTRA"


class EnterpriseCreateRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=160)
    business_type: str = Field(default="HYBRID", description="LOGISTICS / FACTORY / HYBRID")
    tax_code: str = Field(default="0318889999", max_length=32)
    contact_person: str = Field(default="Giám đốc Vận hành", max_length=128)
    contact_phone: str = Field(default="0909888777", max_length=32)
    dataset_version_id: Optional[str] = Field(default=None, description="ID Cụm đô thị liên kết")
    subscription_tier: EnterpriseTier = Field(default=EnterpriseTier.ENT_PRO)
    annual_insurance_premium_vnd: int = Field(default=850000000, ge=0)


class EnterpriseTierUpgradeRequest(BaseModel):
    target_tier: EnterpriseTier
    mutual_aid_enabled: Optional[bool] = None
    shared_pumps_count: Optional[int] = Field(default=None, ge=0, le=20)
    shared_tow_trucks_count: Optional[int] = Field(default=None, ge=0, le=20)


class EnterpriseQuickFacilityInput(BaseModel):
    name: str = Field(..., min_length=2, max_length=128)
    facility_type: str = Field(default="FACTORY", description="WAREHOUSE / FACTORY / EPZ_HUB / PORT_DEPOT")
    lat: float = Field(..., ge=8.0, le=24.0)
    lng: float = Field(..., ge=102.0, le=110.5)
    ground_elevation_offset_cm: float = Field(default=5.0, ge=-50.0, le=200.0)
    inventory_value_vnd: int = Field(default=450000000, ge=0)
    hourly_downtime_loss_vnd: int = Field(default=25000000, ge=0)
    fixed_pumps: int = Field(default=1, ge=0, le=20)
    mobile_pumps_capacity: int = Field(default=2, ge=0, le=20)


class EnterpriseQuickFleetInput(BaseModel):
    count: int = Field(default=1, ge=1, le=30)
    vehicle_type: str = Field(default="LIGHT_TRUCK", description="VAN / LIGHT_TRUCK / MEDIUM_TRUCK / HEAVY_TRUCK")
    max_payload_kg: float = Field(default=1500.0, gt=0)
    max_wading_depth_cm: float = Field(default=35.0, ge=15.0, le=90.0)
    plate_prefix: str = Field(default="51D", max_length=16)


class EnterpriseQuickOrderInput(BaseModel):
    destination_label: str = Field(default="NODE_Q7_03", max_length=64)
    delivery_lat: float = Field(default=10.7520, ge=8.0, le=24.0)
    delivery_lng: float = Field(default=106.7220, ge=102.0, le=110.5)
    order_value_vnd: int = Field(default=35000000, ge=0)
    weight_kg: float = Field(default=300.0, gt=0)
    priority: str = Field(default="HIGH", description="CRITICAL / HIGH / NORMAL")
    deadline_hour: float = Field(default=11.0, ge=1.0, le=24.0)


class EnterpriseAssetIngestRequest(BaseModel):
    facility: Optional[EnterpriseQuickFacilityInput] = None
    fleet: Optional[EnterpriseQuickFleetInput] = None
    order: Optional[EnterpriseQuickOrderInput] = None


class EnterpriseOptimizeRequest(BaseModel):
    rainfall_mm: Optional[float] = Field(default=None, ge=0.0, le=300.0)
    tide_level_m: Optional[float] = Field(default=None, ge=0.5, le=2.5)
    mitigation_budget_cap_vnd: Optional[int] = Field(default=15000000, ge=0)
    strategy_preference: Optional[str] = Field(default=None)


class RescueQuoteRequest(BaseModel):
    lat: float = Field(..., ge=8.0, le=24.0)
    lng: float = Field(..., ge=102.0, le=110.5)
    incident_category: str = Field(default="FLEET_STALL", description="CITIZEN_RESCUE / FLEET_STALL / FLOOD_HAZARD")
    vehicle_subtype: str = Field(default="CAR", description="MOTORBIKE / CAR / LIGHT_TRUCK / HOME_SHOP / FACTORY_B2B")
    reported_depth_cm: float = Field(default=35.0, ge=0.0, le=300.0)
    requester_phone: Optional[str] = Field(default=None)
    requester_tier: Optional[str] = Field(default=None)
    tenant_id: Optional[str] = Field(default=None)
    dataset_version_id: Optional[str] = Field(default=None)


class RescueQuoteResponse(BaseModel):
    status: str = "SUCCESS"
    incident_category: str
    unit_type: str
    unit_label_vi: str
    requester_tier: str
    tier_badge_label: str
    recommended_station_id: Optional[str] = None
    recommended_station_name: Optional[str] = None
    station_kind: str = "PUBLIC_PARTNER"
    distance_km: float
    eta_minutes: float
    effective_depth_cm: float
    route_street_summary: str
    route_polyline: List[List[float]] = Field(default_factory=list)
    base_fare_vnd: int
    distance_fare_vnd: int
    depth_hazard_surcharge_vnd: int
    surge_waived_by_tier: bool
    gross_reference_fare_vnd: int
    tier_discount_vnd: int
    voucher_applied: bool
    final_user_price_vnd: int
    platform_take_rate_pct: float
    platform_commission_vnd: int
    rescuer_payout_vnd: int
    csr_subsidy_vnd: int
    priority_bonus_weight: int
    lexicographic_life_shield: bool
    pricing_regime: str
    economic_explanation_vi: str


class MembershipUpgradeRequest(BaseModel):
    phone_number: str = Field(..., min_length=6, max_length=32)
    member_name: str = Field(default="Khách hàng FEC", max_length=128)
    vehicle_subtype: str = Field(default="CAR", max_length=24)
    target_tier: ConsumerTier


class ChatMessageCreateRequest(BaseModel):
    channel_type: str = Field(default="ENTERPRISE_SUPPORT", description="ENTERPRISE_SUPPORT / SOS_RESCUE_CHAT")
    tenant_id: Optional[str] = Field(default=None)
    incident_code: Optional[str] = Field(default=None)
    sender_role: str = Field(default="ENTERPRISE", description="ENTERPRISE / CITIZEN / COMMAND_CENTER")
    sender_name: str = Field(default="Quản đốc Nhà máy", max_length=128)
    message_text: str = Field(..., min_length=1, max_length=2000)
    trigger_ai_copilot: bool = Field(default=False, description="Mặc định False để nhắn tin trực tiếp Người-Người với Trung tâm Chỉ huy")


class EnterpriseExceptionCreateRequest(BaseModel):
    exception_type: str = Field(
        default="FLOOD_SURGE_AT_FACILITY",
        description="FLOOD_SURGE_AT_FACILITY / PUMP_BREAKDOWN / FLEET_CORRIDOR_BLOCKED / URGENT_PRIORITY_SHIPMENT",
    )
    severity: str = Field(default="CRITICAL", description="CRITICAL / HIGH / MEDIUM")
    location_label: str = Field(..., min_length=2, max_length=160)
    reported_depth_cm: float = Field(default=42.0, ge=0.0, le=250.0)
    description: str = Field(..., min_length=5, max_length=1500)
    confirm_pay_per_use: bool = Field(
        default=False,
        description="Xác nhận trả phí theo lượt (1.500.000đ/lượt) đối với doanh nghiệp gói ENTERPRISE PLUS",
    )


class ConversationStatusUpdateRequest(BaseModel):
    status: str = Field(..., description="OPEN / IN_PROGRESS / RESOLVED")


class EnterpriseExceptionResolveRequest(BaseModel):
    dispatch_override_mode: str = Field(
        default="GRANT_EXTRA_PUMPS",
        description="GRANT_EXTRA_PUMPS / DYNAMIC_SAFE_REROUTE / HOLD_AND_PROTECT",
    )
    extra_pumps_granted: int = Field(default=2, ge=0, le=15)
    command_resolution_note: str = Field(
        default="Trung tâm Chỉ huy đã phê duyệt phương án của Trợ lý AI FEC và đẩy lệnh điều phối mới về đơn vị.",
        min_length=3,
        max_length=1500,
    )
    resolved_by: str = Field(default="Chỉ huy trưởng Trung tâm FEC", max_length=64)
    use_ai_proposal: bool = Field(
        default=False,
        description="Nếu True, tự động áp dụng đúng phương án đề xuất của Trợ lý AI FEC đã lưu trên phiếu ngoại lệ",
    )


class EnterpriseExceptionAiProposeRequest(BaseModel):
    commander_instruction: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Ghi chú/yêu cầu bổ sung của Chỉ huy gửi Trợ lý AI FEC khi phân tích ngoại lệ",
    )


class EnterprisePumpDispatchRequest(BaseModel):
    facility_id: Optional[str] = Field(default=None, description="ID kho/nhà máy cần điều động máy bơm (mặc định cơ sở đầu tiên)")
    pumps_requested: int = Field(default=2, ge=1, le=10, description="Số máy bơm lưu động yêu cầu điều động tới xưởng")
    reported_depth_cm: Optional[float] = Field(default=None, ge=0.0, le=250.0, description="Độ sâu ngập thực tế tại cổng xưởng (cm)")
    note: Optional[str] = Field(
        default="Yêu cầu xuất đội máy bơm lưu động theo lộ trình né ngập tới bảo vệ kho/xưởng.",
        max_length=500,
    )
