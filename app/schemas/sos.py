# -*- coding: utf-8 -*-
"""Pydantic schemas for F08: Field SOS Mobile Portal & AI Rescue Command Center."""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SosIncidentCategory(str, Enum):
    CITIZEN_RESCUE = "CITIZEN_RESCUE"
    FLEET_STALL = "FLEET_STALL"
    FLOOD_HAZARD = "FLOOD_HAZARD"


class SosSeverity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"


class SosStatus(str, Enum):
    PENDING = "PENDING"
    DISPATCHED = "DISPATCHED"
    RESOLVED = "RESOLVED"


class SosUnitType(str, Enum):
    RESPONSE_TEAM = "RESPONSE_TEAM"
    TOW_TRUCK = "TOW_TRUCK"
    MOBILE_PUMP = "MOBILE_PUMP"


class SosJsonCreateRequest(BaseModel):
    reporter_name: str = Field(..., min_length=2, max_length=128)
    reporter_phone: str = Field(..., min_length=6, max_length=32)
    lat: float = Field(..., ge=8.0, le=24.0)
    lng: float = Field(..., ge=102.0, le=110.5)
    incident_category: SosIncidentCategory = Field(default=SosIncidentCategory.CITIZEN_RESCUE)
    address_hint: Optional[str] = Field(default=None, max_length=256)
    people_count: int = Field(default=1, ge=0, le=200)
    has_vulnerable: bool = Field(default=False)
    reported_depth_cm: float = Field(default=30.0, ge=0.0, le=300.0)
    description: Optional[str] = Field(default="", max_length=1500)
    dataset_version_id: Optional[str] = Field(default=None)
    media_url: Optional[str] = Field(default=None)
    requester_tier: Optional[str] = Field(default=None, description="Gói thuê bao của người đặt (FREE / PLUS / PRO / ULTRA / ENT_PLUS / ENT_PRO / ENT_ULTRA)")
    vehicle_subtype: Optional[str] = Field(default="CAR_OR_TRUCK", description="MOTORBIKE / CAR / LIGHT_TRUCK / HOME_SHOP / FACTORY_B2B")
    tenant_id: Optional[str] = Field(default=None, description="ID doanh nghiệp/nhà máy đặt cứu hộ B2B (nếu có)")


class SosDispatchConfirmRequest(BaseModel):
    station_id: Optional[str] = Field(default=None, description="ID trạm cứu hộ chỉ định (bỏ trống sẽ dùng trạm tối ưu AI đề xuất)")
    unit_type: Optional[SosUnitType] = Field(default=None, description="Loại phương tiện/đội điều động")
    dispatch_note: Optional[str] = Field(default=None, max_length=500, description="Ghi chú chỉ huy hiện trường")


class SosResolveRequest(BaseModel):
    resolution_note: Optional[str] = Field(default="Đã tiếp cận và ứng cứu an toàn.", max_length=500)


class StationCapacityItem(BaseModel):
    station_id: str
    name: str
    lat: float
    lng: float
    response_teams_total: int
    response_teams_busy: int
    response_teams_available: int
    tow_trucks_total: int
    tow_trucks_busy: int
    tow_trucks_available: int
    mobile_pumps_total: int
    mobile_pumps_busy: int
    mobile_pumps_available: int


class SosIncidentItem(BaseModel):
    id: str
    incident_code: str
    dataset_version_id: Optional[str] = None
    cluster_name: Optional[str] = None
    incident_category: str
    reporter_name: str
    reporter_phone: str
    lat: float
    lng: float
    address_hint: Optional[str] = None
    people_count: int
    has_vulnerable: bool
    reported_depth_cm: float
    predicted_depth_cm: float
    effective_depth_cm: float
    description: Optional[str] = None
    media_url: Optional[str] = None
    priority_score: int
    severity_level: str
    ai_triage_note: Optional[str] = None
    status: str
    suggested_station_id: Optional[str] = None
    suggested_station_name: Optional[str] = None
    assigned_station_id: Optional[str] = None
    assigned_station_name: Optional[str] = None
    assigned_unit_type: str
    eta_minutes: Optional[float] = None
    route_distance_km: Optional[float] = None
    route_polyline: List[List[float]] = Field(default_factory=list)
    route_street_summary: Optional[str] = None
    dispatched_by: Optional[str] = None
    dispatch_note: Optional[str] = None
    requester_tier: str = "FREE"
    tenant_id: Optional[str] = None
    vehicle_subtype: str = "CAR_OR_TRUCK"
    gross_reference_fare_vnd: int = 0
    tier_discount_vnd: int = 0
    final_user_price_vnd: int = 0
    platform_take_rate_pct: float = 0.0
    platform_commission_vnd: int = 0
    rescuer_payout_vnd: int = 0
    csr_subsidy_vnd: int = 0
    pricing_regime: str = "HUMANITARIAN_ZERO_FEE"
    created_at: str
    dispatched_at: Optional[str] = None
    resolved_at: Optional[str] = None


class SosDashboardResponse(BaseModel):
    status: str = "SUCCESS"
    dataset_version_id: Optional[str] = None
    kpis: Dict[str, Any]
    stations: List[StationCapacityItem]
    incidents: List[SosIncidentItem]


class SosAiAssignmentSuggestion(BaseModel):
    incident_id: str
    incident_code: str
    severity_level: str
    priority_score: int
    recommended_station_id: str
    recommended_station_name: str
    unit_type: str
    eta_minutes: float
    route_distance_km: float
    rationale: str


class SosAiPlanResponse(BaseModel):
    status: str = "SUCCESS"
    solver_engine: str = "OR_TOOLS_MILP_ASSIGNMENT"
    human_in_the_loop_notice: str
    pending_count: int
    assigned_in_plan_count: int
    queued_due_to_capacity_count: int
    suggestions: List[SosAiAssignmentSuggestion]
