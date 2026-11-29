# -*- coding: utf-8 -*-
"""
FEC Database Models - SQLAlchemy 2.0 ORM Schema.
Complies with 16 core entities specified in FEC Master Specification and Database Design.
Supports SQLite (Local Demo) and PostgreSQL 16 + PostGIS (Cloud).
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Integer,
    BigInteger,
    Float,
    Boolean,
    DateTime,
    Text,
    ForeignKey,
    Index,
    UniqueConstraint
)
from sqlalchemy.orm import relationship
from app.core.database import Base


def generate_uuid() -> str:
    """Generate 36-char UUID string."""
    return str(uuid.uuid4())


def utc_now() -> datetime:
    """Get current UTC timestamp."""
    return datetime.now(timezone.utc)


# ==============================================================================
# AUTHENTICATION & ACCESS CONTROL
# ==============================================================================

class User(Base):
    """System user with Role-Based Access Control (RBAC)."""
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(128), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(128), nullable=False)
    role = Column(String(32), nullable=False, default="ROLE_DISPATCHER")
    tenant_id = Column(String(36), nullable=True, index=True)
    station_name = Column(String(128), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


# ==============================================================================
# MODULE F01: DATA CENTER & INGESTION ENTITIES
# ==============================================================================

class FileAsset(Base):
    """Raw uploaded file metadata with SHA-256 immutability audit."""
    __tablename__ = "file_assets"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    original_name = Column(String(255), nullable=False)
    storage_key = Column(String(512), nullable=False)
    checksum_sha256 = Column(String(64), nullable=False)
    size_bytes = Column(BigInteger, nullable=False)
    uploaded_by = Column(String(64), default="admin", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    import_batches = relationship("ImportBatch", back_populates="file_asset", cascade="all, delete-orphan")


class ImportBatch(Base):
    """Lifecycle tracking for multi-sheet ingestion batch."""
    __tablename__ = "import_batches"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    file_asset_id = Column(String(36), ForeignKey("file_assets.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(String(36), nullable=True, index=True)
    status = Column(String(32), default="PROCESSING", nullable=False)
    total_files = Column(Integer, default=1, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    file_asset = relationship("FileAsset", back_populates="import_batches")
    sheet_imports = relationship("SheetImport", back_populates="batch", cascade="all, delete-orphan")


class SheetImport(Base):
    """Per-sheet mapping configuration, validation results, and anomaly flags."""
    __tablename__ = "sheet_imports"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    batch_id = Column(String(36), ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False)
    sheet_name = Column(String(64), nullable=False)
    mapping_config_json = Column(Text, nullable=True)
    profile_json = Column(Text, nullable=True)
    validation_errors_json = Column(Text, nullable=True)
    status = Column(String(32), default="PENDING", nullable=False)
    row_count = Column(Integer, default=0, nullable=False)
    valid_row_count = Column(Integer, default=0, nullable=False)
    rejected_row_count = Column(Integer, default=0, nullable=False)

    # Relationships
    batch = relationship("ImportBatch", back_populates="sheet_imports")


class Dataset(Base):
    """Business dataset catalog entry."""
    __tablename__ = "datasets"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(128), nullable=False)
    domain = Column(String(64), default="LOGISTICS_Q7", nullable=False)
    current_version_no = Column(Integer, default=1, nullable=False)
    readiness_status = Column(String(32), default="READY", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    versions = relationship("DatasetVersion", back_populates="dataset", cascade="all, delete-orphan")


class DatasetVersion(Base):
    """Immutable data snapshot version ensuring 100% experiment reproducibility."""
    __tablename__ = "dataset_versions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    version_no = Column(Integer, nullable=False)
    checksum_sha256 = Column(String(64), nullable=False)
    provenance_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("dataset_id", "version_no", name="uq_dataset_version"),
    )

    # Relationships
    dataset = relationship("Dataset", back_populates="versions")
    facilities = relationship("Facility", back_populates="dataset_version", cascade="all, delete-orphan")
    fleet_vehicles = relationship("FleetVehicle", back_populates="dataset_version", cascade="all, delete-orphan")
    logistics_orders = relationship("LogisticsOrder", back_populates="dataset_version", cascade="all, delete-orphan")
    scenarios = relationship("Scenario", back_populates="dataset_version")


# ==============================================================================
# PHYSICAL INFRASTRUCTURE & NETWORK ENTITIES
# ==============================================================================

class Facility(Base):
    """Warehouse / factory / EPZ logistics depot profile and inventory/downtime exposure values."""
    __tablename__ = "facilities"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(String(36), nullable=True, index=True)
    name = Column(String(128), nullable=False)
    facility_type = Column(String(32), default="WAREHOUSE", nullable=False)  # WAREHOUSE, FACTORY, EPZ_HUB, PORT_DEPOT
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    ground_elevation_offset_cm = Column(Float, default=0.0, nullable=False)
    inventory_value_vnd = Column(BigInteger, nullable=False)
    hourly_downtime_loss_vnd = Column(BigInteger, default=0, nullable=False)
    fixed_pumps = Column(Integer, default=1, nullable=False)
    mobile_pumps_capacity = Column(Integer, default=2, nullable=False)

    # Relationships
    dataset_version = relationship("DatasetVersion", back_populates="facilities")


class RoadSegment(Base):
    """Urban road graph edge with elevation and geometric representation."""
    __tablename__ = "road_segments"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    from_node = Column(String(64), nullable=False)
    to_node = Column(String(64), nullable=False)
    distance_km = Column(Float, nullable=False)
    elevation_m = Column(Float, nullable=False)
    speed_limit_kmh = Column(Integer, default=40, nullable=False)
    road_name = Column(String(128), nullable=True)
    highway_type = Column(String(32), nullable=True)
    oneway = Column(Boolean, default=False, nullable=False)
    source = Column(String(32), default="MANUAL", nullable=False)  # OSM_REAL, EXCEL_IMPORT, MANUAL
    geom = Column(Text, nullable=True)  # Multi-vertex GeoJSON LineString coordinates

    # Relationships
    flood_predictions = relationship("FloodPrediction", back_populates="road_segment")
    flood_locations = relationship("FloodLocation", back_populates="road_segment")


class FleetVehicle(Base):
    """Commercial vehicle specification with hashed plate (Decree 13/2023/ND-CP)."""
    __tablename__ = "fleet_vehicles"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(String(36), nullable=True, index=True)
    plate_no_hash = Column(String(64), nullable=False)
    vehicle_type = Column(String(32), default="LIGHT_TRUCK", nullable=False)
    max_payload_kg = Column(Float, default=1500.0, nullable=False)
    capacity_volume_m3 = Column(Float, default=8.0, nullable=False)
    max_wading_depth_cm = Column(Float, nullable=False)
    fuel_consumption_per_100km = Column(Float, default=11.5, nullable=False)
    hourly_cost_vnd = Column(Integer, default=150000, nullable=False)
    operating_cost_per_km_vnd = Column(Integer, default=12000, nullable=False)
    current_status = Column(String(32), default="AVAILABLE", nullable=False)  # AVAILABLE, IN_TRANSIT, MAINTENANCE, STALLED_FLOOD
    current_lat = Column(Float, default=10.7325, nullable=False)
    current_lng = Column(Float, default=106.7215, nullable=False)

    # Relationships
    dataset_version = relationship("DatasetVersion", back_populates="fleet_vehicles")


class LogisticsOrder(Base):
    """Daily delivery orders with SLA commitment and anonymized customer node."""
    __tablename__ = "logistics_orders"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(String(36), nullable=True, index=True)
    destination_node = Column(String(64), nullable=False)
    customer_node_code = Column(String(64), nullable=False)
    order_value_vnd = Column(BigInteger, nullable=False)
    deadline_hour = Column(Float, nullable=False)
    sla_penalty_rate_vnd_per_hour = Column(Integer, default=500000, nullable=False)
    priority = Column(String(16), default="NORMAL", nullable=False)  # CRITICAL, HIGH, NORMAL
    delivery_lat = Column(Float, default=10.7350, nullable=False)
    delivery_lng = Column(Float, default=106.7250, nullable=False)
    time_window_start_hour = Column(Float, default=7.0, nullable=False)
    time_window_end_hour = Column(Float, default=11.0, nullable=False)
    order_status = Column(String(32), default="PENDING", nullable=False)  # PENDING, DISPATCHED, DELIVERED, DELAYED, CANCELLED
    weight_kg = Column(Float, default=50.0, nullable=False)
    volume_m3 = Column(Float, default=0.5, nullable=False)

    # Relationships
    dataset_version = relationship("DatasetVersion", back_populates="logistics_orders")


class EmergencyStation(Base):
    """Emergency rescue station inventory (tow trucks, high-capacity mobile pumps, or B2B Mutual-Aid)."""
    __tablename__ = "emergency_stations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    partner_tenant_id = Column(String(36), nullable=True, index=True)
    station_kind = Column(String(24), default="PUBLIC_PARTNER", nullable=False)  # PUBLIC_PARTNER, MUTUAL_AID_B2B
    name = Column(String(128), nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    tow_trucks_count = Column(Integer, default=2, nullable=False)
    mobile_pumps_count = Column(Integer, default=3, nullable=False)
    response_teams_count = Column(Integer, default=6, nullable=False)


# ==============================================================================
# SCENARIO SIMULATION & PREDICTION ENTITIES
# ==============================================================================

class Scenario(Base):
    """What-If environmental scenario and mitigation budget parameters."""
    __tablename__ = "scenarios"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id"), nullable=False)
    name = Column(String(128), nullable=False)
    rainfall_accum_3h_mm = Column(Float, default=85.0, nullable=False)
    peak_tide_level_m = Column(Float, default=1.68, nullable=False)
    peak_flood_hour = Column(Float, default=17.0, nullable=False)
    mitigation_budget_cap_vnd = Column(Integer, default=10000000, nullable=False)
    command_directive_json = Column(Text, nullable=True)  # Active Command Center AI Copilot directive synced to /enterprise
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    dataset_version = relationship("DatasetVersion", back_populates="scenarios")
    flood_predictions = relationship("FloodPrediction", back_populates="scenario", cascade="all, delete-orphan")
    optimization_runs = relationship("OptimizationRun", back_populates="scenario", cascade="all, delete-orphan")


class FloodPrediction(Base):
    """Dynamic road inundation forecast per horizon (Nowcasting)."""
    __tablename__ = "flood_predictions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    scenario_id = Column(String(36), ForeignKey("scenarios.id", ondelete="CASCADE"), nullable=False)
    segment_id = Column(String(36), ForeignKey("road_segments.id"), nullable=False)
    horizon_min = Column(Integer, nullable=False)
    predicted_depth_cm = Column(Float, nullable=False)
    severity_level = Column(String(32), nullable=False)

    __table_args__ = (
        Index("idx_flood_pred_scenario_horizon", "scenario_id", "horizon_min"),
    )

    # Relationships
    scenario = relationship("Scenario", back_populates="flood_predictions")
    road_segment = relationship("RoadSegment", back_populates="flood_predictions")


class FloodLocation(Base):
    """Specific urban flood observation point, monitoring gauge, or vulnerable location."""
    __tablename__ = "flood_locations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    segment_id = Column(String(36), ForeignKey("road_segments.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(128), nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    elevation_m = Column(Float, default=1.2, nullable=False)
    district = Column(String(64), default="Quận 7", nullable=False)
    ward = Column(String(64), nullable=True)
    critical_threshold_cm = Column(Float, default=35.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    road_segment = relationship("RoadSegment", back_populates="flood_locations")
    observations = relationship("FloodObservation", back_populates="location", cascade="all, delete-orphan")


class FloodObservation(Base):
    """Historical or real-time ground flood observation sensor reading."""
    __tablename__ = "flood_observations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    location_id = Column(String(36), ForeignKey("flood_locations.id", ondelete="CASCADE"), nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False)
    rainfall_accum_1h_mm = Column(Float, default=0.0, nullable=False)
    rainfall_accum_3h_mm = Column(Float, default=0.0, nullable=False)
    tide_level_m = Column(Float, default=1.0, nullable=False)
    water_depth_cm = Column(Float, default=0.0, nullable=False)
    severity_level = Column(String(32), default="GREEN_SAFE", nullable=False)
    source_type = Column(String(32), default="OBSERVED", nullable=False)  # OBSERVED vs SYNTHETIC
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        Index("idx_flood_obs_location_timestamp", "location_id", "timestamp"),
    )

    # Relationships
    location = relationship("FloodLocation", back_populates="observations")


# ==============================================================================
# OPTIMIZATION, DISPATCH & ECONOMIC LEDGER ENTITIES
# ==============================================================================

class OptimizationRun(Base):
    """Execution session of Google OR-Tools solver."""
    __tablename__ = "optimization_runs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    scenario_id = Column(String(36), ForeignKey("scenarios.id"), nullable=False)
    solver_status = Column(String(32), nullable=False)  # OPTIMAL, FEASIBLE, INFEASIBLE, TIMEOUT
    solve_time_ms = Column(Integer, nullable=False)
    approval_status = Column(String(32), default="PENDING_APPROVAL", nullable=False)  # PENDING_APPROVAL, APPROVED, REJECTED, EXECUTED
    approved_by = Column(String(64), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    approval_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    scenario = relationship("Scenario", back_populates="optimization_runs")
    dispatch_plans = relationship("DispatchPlan", back_populates="optimization_run", cascade="all, delete-orphan")
    economic_ledger = relationship("EconomicLedger", back_populates="optimization_run", uselist=False, cascade="all, delete-orphan")


class DispatchPlan(Base):
    """Fleet schedule, timing strategy, and waypoint route path."""
    __tablename__ = "dispatch_plans"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    run_id = Column(String(36), ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False)
    vehicle_id = Column(String(36), nullable=False)
    planned_departure = Column(String(16), nullable=False)
    dispatch_strategy = Column(String(32), nullable=False)  # PRE_DISPATCH, HOLD_AND_WAIT, DYNAMIC_REROUTE
    route_path_json = Column(Text, nullable=False)
    route_geometry_json = Column(Text, nullable=True)  # Exact Flood-Aware OSM polyline [[lat, lng], ...]

    __table_args__ = (
        Index("idx_dispatch_plans_run", "run_id"),
    )

    # Relationships
    optimization_run = relationship("OptimizationRun", back_populates="dispatch_plans")


class EconomicLedger(Base):
    """Financial ledger balancing TEEL baseline, optimized, avoided loss, and ROI."""
    __tablename__ = "economic_ledgers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    run_id = Column(String(36), ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=True)
    scenario_id = Column(String(36), ForeignKey("scenarios.id", ondelete="SET NULL"), nullable=True)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True)
    baseline_teel_vnd = Column(BigInteger, nullable=False)
    optimized_teel_vnd = Column(BigInteger, nullable=False)
    gross_avoided_loss_vnd = Column(BigInteger, nullable=False)
    total_mitigation_cost_vnd = Column(BigInteger, nullable=False)
    net_economic_benefit_vnd = Column(BigInteger, nullable=False)
    roi_multiplier = Column(String(16), nullable=False)
    savings_rate_percent = Column(Float, nullable=False)
    net_savings_rate_percent = Column(Float, default=0.0, nullable=False)
    breakdown_json = Column(Text, nullable=True)
    provenance = Column(String(32), default="[AUDITED_CALCULATION]", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    optimization_run = relationship("OptimizationRun", back_populates="economic_ledger")


# ==============================================================================
# F08: FIELD SOS & AI RESCUE INCIDENTS
# ==============================================================================

class SosIncident(Base):
    """Field SOS emergency incident reported by citizens, KCX workers, or fleet drivers."""
    __tablename__ = "sos_incidents"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    incident_code = Column(String(24), unique=True, nullable=False, index=True)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    incident_category = Column(String(32), default="CITIZEN_RESCUE", nullable=False)  # CITIZEN_RESCUE, FLEET_STALL, FLOOD_HAZARD
    reporter_name = Column(String(128), nullable=False)
    reporter_phone = Column(String(32), nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    address_hint = Column(String(256), nullable=True)
    people_count = Column(Integer, default=1, nullable=False)
    has_vulnerable = Column(Boolean, default=False, nullable=False)  # Trẻ em / Người già / Cần y tế
    reported_depth_cm = Column(Float, default=0.0, nullable=False)
    predicted_depth_cm = Column(Float, default=0.0, nullable=False)
    description = Column(Text, nullable=True)
    media_url = Column(String(512), nullable=True)
    priority_score = Column(Integer, default=50, nullable=False)
    severity_level = Column(String(24), default="HIGH", nullable=False)  # CRITICAL, HIGH, MEDIUM
    ai_triage_note = Column(Text, nullable=True)
    status = Column(String(24), default="PENDING", nullable=False, index=True)  # PENDING, DISPATCHED, RESOLVED
    suggested_station_id = Column(String(36), ForeignKey("emergency_stations.id", ondelete="SET NULL"), nullable=True)
    assigned_station_id = Column(String(36), ForeignKey("emergency_stations.id", ondelete="SET NULL"), nullable=True)
    assigned_unit_type = Column(String(32), default="RESPONSE_TEAM", nullable=False)  # RESPONSE_TEAM, TOW_TRUCK, MOBILE_PUMP
    eta_minutes = Column(Float, nullable=True)
    route_distance_km = Column(Float, nullable=True)
    route_geometry_json = Column(Text, nullable=True)  # [[lat, lng], ...] flood-aware rescue polyline
    route_street_summary = Column(String(256), nullable=True)
    dispatched_by = Column(String(64), nullable=True)
    dispatch_note = Column(Text, nullable=True)
    requester_tier = Column(String(24), default="FREE", nullable=False)
    tenant_id = Column(String(36), nullable=True, index=True)
    vehicle_subtype = Column(String(24), default="CAR_OR_TRUCK", nullable=False)
    gross_reference_fare_vnd = Column(Integer, default=0, nullable=False)
    tier_discount_vnd = Column(Integer, default=0, nullable=False)
    final_user_price_vnd = Column(Integer, default=0, nullable=False)
    platform_take_rate_pct = Column(Float, default=0.0, nullable=False)
    platform_commission_vnd = Column(Integer, default=0, nullable=False)
    rescuer_payout_vnd = Column(Integer, default=0, nullable=False)
    csr_subsidy_vnd = Column(Integer, default=0, nullable=False)
    pricing_regime = Column(String(32), default="HUMANITARIAN_ZERO_FEE", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    dispatched_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("idx_sos_dataset_status", "dataset_version_id", "status"),
    )


# ==============================================================================
# FEC 3.0: MULTI-TENANT ENTERPRISE SaaS, CONSUMER PASS & HYBRID MESSAGING
# ==============================================================================

class EnterpriseTenant(Base):
    """Enterprise Logistics & Manufacturing Factory Tenant Registry (FEC 3.0 B2B SaaS + Mutual-Aid)."""
    __tablename__ = "enterprise_tenants"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_code = Column(String(32), unique=True, nullable=False, index=True)
    company_name = Column(String(160), nullable=False)
    business_type = Column(String(32), default="LOGISTICS", nullable=False)  # LOGISTICS, FACTORY, HYBRID
    tax_code = Column(String(32), default="0318001234", nullable=False)
    contact_person = Column(String(128), default="Giám đốc Vận hành", nullable=False)
    contact_phone = Column(String(32), default="0909123456", nullable=False)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    subscription_tier = Column(String(24), default="ENT_PRO", nullable=False)  # ENT_PLUS, ENT_PRO, ENT_ULTRA
    monthly_fee_vnd = Column(Integer, default=11900000, nullable=False)
    b2b_vouchers_remaining = Column(Integer, default=0, nullable=False)
    mutual_aid_enabled = Column(Boolean, default=False, nullable=False)
    shared_pumps_count = Column(Integer, default=0, nullable=False)
    shared_tow_trucks_count = Column(Integer, default=0, nullable=False)
    mutual_aid_earned_vnd = Column(BigInteger, default=0, nullable=False)
    annual_insurance_premium_vnd = Column(BigInteger, default=850000000, nullable=False)
    b2b2c_seats_included = Column(Integer, default=50, nullable=False)
    conversation_status = Column(String(24), default="OPEN", nullable=False)  # OPEN, IN_PROGRESS, RESOLVED
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ConsumerMembership(Base):
    """B2C Citizen, KCX Worker, Driver & Shop-Owner Rescue Pass (FREE / PLUS / PRO / ULTRA)."""
    __tablename__ = "consumer_memberships"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    phone_number = Column(String(32), unique=True, nullable=False, index=True)
    member_name = Column(String(128), default="Người dùng FEC", nullable=False)
    vehicle_subtype = Column(String(24), default="CAR", nullable=False)  # MOTORBIKE, CAR, LIGHT_TRUCK, HOME_SHOP
    tier = Column(String(24), default="FREE", nullable=False)  # FREE, PLUS, PRO, ULTRA
    monthly_fee_vnd = Column(Integer, default=0, nullable=False)
    vouchers_remaining = Column(Integer, default=0, nullable=False)
    sponsor_tenant_id = Column(String(36), nullable=True, index=True)  # B2B2C enterprise benefit sponsor
    updated_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class PlatformMessage(Base):
    """Two-way Live Messaging Thread linking Enterprises/Citizens with AI Copilot & Human Command Center."""
    __tablename__ = "platform_messages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    channel_type = Column(String(32), default="ENTERPRISE_SUPPORT", nullable=False, index=True)  # ENTERPRISE_SUPPORT, SOS_RESCUE_CHAT
    tenant_id = Column(String(36), nullable=True, index=True)
    incident_code = Column(String(24), nullable=True, index=True)
    sender_role = Column(String(32), nullable=False)  # ENTERPRISE, CITIZEN, AI_SYSTEM, COMMAND_CENTER
    sender_name = Column(String(128), nullable=False)
    message_text = Column(Text, nullable=False)
    metadata_json = Column(Text, nullable=True)
    is_read_by_command = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        Index("idx_platform_msg_created", created_at.asc()),
    )


class EnterpriseException(Base):
    """Operational field exception escalated by an Enterprise/Factory to the Central Command Center."""
    __tablename__ = "enterprise_exceptions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    exception_code = Column(String(24), unique=True, nullable=False, index=True)
    tenant_id = Column(String(36), ForeignKey("enterprise_tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    exception_type = Column(String(40), default="FLOOD_SURGE_AT_FACILITY", nullable=False)
    severity = Column(String(20), default="HIGH", nullable=False)  # CRITICAL, HIGH, MEDIUM
    location_label = Column(String(160), nullable=False)
    reported_depth_cm = Column(Float, default=35.0, nullable=False)
    description = Column(Text, nullable=False)
    status = Column(String(32), default="OPEN", nullable=False, index=True)  # OPEN, RESOLVED_REDISPATCHED
    billing_mode = Column(String(32), default="INCLUDED_SLA", nullable=False)  # INCLUDED_VIP_SLA, INCLUDED_SLA, PAY_PER_USE
    exception_fee_vnd = Column(Integer, default=0, nullable=False)
    sla_target_minutes = Column(Integer, default=15, nullable=False)
    extra_pumps_granted = Column(Integer, default=0, nullable=False)
    dispatch_override_mode = Column(String(32), nullable=True)  # GRANT_EXTRA_PUMPS, DYNAMIC_SAFE_REROUTE, HOLD_AND_PROTECT
    command_resolution_note = Column(Text, nullable=True)
    ai_proposal_json = Column(Text, nullable=True)
    ai_analysis_summary = Column(Text, nullable=True)
    resolved_by = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


# ==============================================================================
# AUDITABILITY & GOVERNANCE
# ==============================================================================

class AuditLog(Base):
    """Append-only audit trail logging Human-in-the-Loop decisions."""
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(64), nullable=False)
    action_type = Column(String(64), nullable=False)
    old_state_json = Column(Text, nullable=True)
    new_state_json = Column(Text, nullable=True)
    timestamp = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        Index("idx_audit_logs_timestamp_desc", timestamp.desc()),
    )
