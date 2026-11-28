# -*- coding: utf-8 -*-
"""
Pydantic Schemas for FEC Relational Entities.
Used for serialization, response envelopes, and API data validation.
"""

from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class FileAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    original_name: str
    storage_key: str
    checksum_sha256: str
    size_bytes: int
    uploaded_by: str
    created_at: datetime


class ImportBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    file_asset_id: str
    status: str
    total_files: int
    created_at: datetime
    finished_at: Optional[datetime] = None


class SheetImportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    batch_id: str
    sheet_name: str
    mapping_config_json: Optional[str] = None
    profile_json: Optional[str] = None
    validation_errors_json: Optional[str] = None
    status: str
    row_count: int
    valid_row_count: int
    rejected_row_count: int


class DatasetBase(BaseModel):
    name: str
    domain: str = "LOGISTICS_Q7"


class DatasetCreate(DatasetBase):
    pass


class DatasetResponse(DatasetBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    current_version_no: int
    readiness_status: str
    created_at: datetime


class DatasetVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    version_no: int
    checksum_sha256: str
    provenance_json: Optional[str] = None
    created_at: datetime


class FacilityBase(BaseModel):
    name: str
    facility_type: str = "WAREHOUSE"
    lat: float
    lng: float
    ground_elevation_offset_cm: float = 0.0
    inventory_value_vnd: int
    hourly_downtime_loss_vnd: int = 0
    fixed_pumps: int = 1
    mobile_pumps_capacity: int = 2


class FacilityResponse(FacilityBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_version_id: str


class RoadSegmentBase(BaseModel):
    from_node: str
    to_node: str
    distance_km: float
    elevation_m: float
    speed_limit_kmh: int = 40
    geom: Optional[str] = None


class RoadSegmentResponse(RoadSegmentBase):
    model_config = ConfigDict(from_attributes=True)

    id: str


class FleetVehicleBase(BaseModel):
    plate_no_hash: str
    vehicle_type: str = "LIGHT_TRUCK"
    max_payload_kg: float = 1500.0
    max_wading_depth_cm: float
    fuel_consumption_per_100km: float = 11.5
    hourly_cost_vnd: int = 150000


class FleetVehicleResponse(FleetVehicleBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_version_id: str


class LogisticsOrderBase(BaseModel):
    destination_node: str
    customer_node_code: str
    order_value_vnd: int
    deadline_hour: float
    sla_penalty_rate_vnd_per_hour: int = 500000


class LogisticsOrderResponse(LogisticsOrderBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_version_id: str


class EmergencyStationBase(BaseModel):
    name: str
    lat: float
    lng: float
    tow_trucks_count: int = 2
    mobile_pumps_count: int = 3
    response_teams_count: int = 6


class EmergencyStationResponse(EmergencyStationBase):
    model_config = ConfigDict(from_attributes=True)

    id: str


class ScenarioBase(BaseModel):
    name: str
    rainfall_accum_3h_mm: float = 85.0
    peak_tide_level_m: float = 1.68
    mitigation_budget_cap_vnd: int = 10000000


class ScenarioCreate(ScenarioBase):
    dataset_version_id: str


class ScenarioResponse(ScenarioBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_version_id: str
    created_at: datetime


class FloodPredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scenario_id: str
    segment_id: str
    horizon_min: int
    predicted_depth_cm: float
    severity_level: str


class OptimizationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scenario_id: str
    solver_status: str
    solve_time_ms: int
    created_at: datetime


class DispatchPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    vehicle_id: str
    planned_departure: str
    dispatch_strategy: str
    route_path_json: str


class EconomicLedgerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: Optional[str] = None
    dataset_version_id: Optional[str] = None
    baseline_teel_vnd: int
    optimized_teel_vnd: int
    gross_avoided_loss_vnd: int
    total_mitigation_cost_vnd: int
    net_economic_benefit_vnd: int
    roi_multiplier: str
    savings_rate_percent: float
    net_savings_rate_percent: float = 0.0
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    action_type: str
    old_state_json: Optional[str] = None
    new_state_json: Optional[str] = None
    timestamp: datetime
