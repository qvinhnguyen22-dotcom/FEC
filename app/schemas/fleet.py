# -*- coding: utf-8 -*-
"""Pydantic schemas for Fleet Management (F04/F05 logistics entities)."""

from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator


class VehicleStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    IN_TRANSIT = "IN_TRANSIT"
    MAINTENANCE = "MAINTENANCE"
    STALLED_FLOOD = "STALLED_FLOOD"


class VehicleType(str, Enum):
    LIGHT_TRUCK = "LIGHT_TRUCK"
    MEDIUM_TRUCK = "MEDIUM_TRUCK"
    HEAVY_TRUCK = "HEAVY_TRUCK"
    VAN = "VAN"
    MOTORBIKE = "MOTORBIKE"


class FleetVehicleBase(BaseModel):
    vehicle_type: VehicleType = Field(default=VehicleType.LIGHT_TRUCK, description="Chủng loại phương tiện")
    max_payload_kg: float = Field(default=1500.0, ge=0.0, description="Tải trọng tối đa (kg)")
    capacity_volume_m3: float = Field(default=8.0, ge=0.0, description="Thể tích thùng xe (m3)")
    max_wading_depth_cm: float = Field(default=35.0, ge=0.0, le=150.0, description="Giới hạn lội nước tối đa (cm)")
    fuel_consumption_per_100km: float = Field(default=11.5, ge=0.0, description="Mức tiêu hao nhiên liệu (L/100km)")
    hourly_cost_vnd: int = Field(default=150000, ge=0, description="Đơn giá vận hành theo giờ (VNĐ/h)")
    operating_cost_per_km_vnd: int = Field(default=12000, ge=0, description="Chi phí biến đổi theo km (VNĐ/km)")
    current_status: VehicleStatus = Field(default=VehicleStatus.AVAILABLE, description="Trạng thái vận hành hiện tại")
    current_lat: float = Field(default=10.7325, ge=10.0, le=11.5, description="Vĩ độ hiện tại (WGS84)")
    current_lng: float = Field(default=106.7215, ge=106.0, le=107.5, description="Kinh độ hiện tại (WGS84)")


class FleetVehicleCreate(FleetVehicleBase):
    dataset_version_id: str = Field(description="ID phiên bản dataset quản lý xe")
    license_plate: Optional[str] = Field(default=None, description="Biển số gốc (sẽ được tự động băm SHA-256 theo NĐ 13/2023)")
    plate_no_hash: Optional[str] = Field(default=None, description="Mã băm SHA-256 biển số xe")

    @field_validator("plate_no_hash", mode="before")
    def ensure_plate_or_hash(cls, v, values):
        return v


class FleetVehicleUpdate(BaseModel):
    vehicle_type: Optional[VehicleType] = None
    max_payload_kg: Optional[float] = Field(default=None, ge=0.0)
    capacity_volume_m3: Optional[float] = Field(default=None, ge=0.0)
    max_wading_depth_cm: Optional[float] = Field(default=None, ge=0.0, le=150.0)
    fuel_consumption_per_100km: Optional[float] = Field(default=None, ge=0.0)
    hourly_cost_vnd: Optional[int] = Field(default=None, ge=0)
    operating_cost_per_km_vnd: Optional[int] = Field(default=None, ge=0)
    current_status: Optional[VehicleStatus] = None
    current_lat: Optional[float] = Field(default=None, ge=10.0, le=11.5)
    current_lng: Optional[float] = Field(default=None, ge=106.0, le=107.5)


class FleetVehicleResponse(FleetVehicleBase):
    id: str
    dataset_version_id: str
    plate_no_hash: str

    model_config = {"from_attributes": True}


class WadingSafetyCheck(BaseModel):
    vehicle_id: str
    plate_no_hash: str
    max_wading_depth_cm: float
    flood_depth_cm: float
    is_safe_to_traverse: bool
    p_stall: float
    stall_recovery_cost_vnd: int
    recommended_action: str  # PASS, CAUTION_SLOW, REROUTE_MANDATORY, HOLD_AND_PROTECT
    safety_margin_cm: float


class FleetSummary(BaseModel):
    total_vehicles: int
    available_count: int
    in_transit_count: int
    maintenance_count: int
    stalled_flood_count: int
    total_payload_kg: float
    total_volume_m3: float
    average_wading_depth_cm: float
