# -*- coding: utf-8 -*-
"""Fleet Management Service (F04/F05 Fleet Operations)."""

import hashlib
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.schema import FleetVehicle
from app.schemas.fleet import (
    FleetVehicleCreate,
    FleetVehicleUpdate,
    VehicleStatus,
    VehicleType,
    WadingSafetyCheck,
    FleetSummary,
)
from app.services.economic_engine.formulas import calculate_p_stall


def anonymize_plate(plate: str) -> str:
    """Hash raw license plate using SHA-256 (Decree 13/2023/ND-CP)."""
    clean_plate = plate.strip().upper().replace(" ", "").replace("-", "").replace(".", "")
    return hashlib.sha256(clean_plate.encode("utf-8")).hexdigest()[:16]


class FleetService:
    def __init__(self, db: Session):
        self.db = db

    def get_vehicles(
        self,
        dataset_version_id: Optional[str] = None,
        status: Optional[VehicleStatus] = None,
        vehicle_type: Optional[VehicleType] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[FleetVehicle]:
        """Query fleet vehicles with optional filtering."""
        query = self.db.query(FleetVehicle)
        if dataset_version_id:
            query = query.filter(FleetVehicle.dataset_version_id == dataset_version_id)
        if status:
            query = query.filter(FleetVehicle.current_status == status.value)
        if vehicle_type:
            query = query.filter(FleetVehicle.vehicle_type == vehicle_type.value)
        return query.offset(skip).limit(limit).all()

    def get_vehicle_by_id(self, vehicle_id: str) -> Optional[FleetVehicle]:
        """Fetch a single fleet vehicle by ID."""
        return self.db.query(FleetVehicle).filter(FleetVehicle.id == vehicle_id).first()

    def create_vehicle(self, data: FleetVehicleCreate) -> FleetVehicle:
        """Create a new vehicle with PII plate anonymization."""
        if data.license_plate:
            plate_hash = anonymize_plate(data.license_plate)
        elif data.plate_no_hash:
            plate_hash = data.plate_no_hash
        else:
            plate_hash = anonymize_plate("UNKNOWN_PLATE")

        vehicle = FleetVehicle(
            dataset_version_id=data.dataset_version_id,
            plate_no_hash=plate_hash,
            vehicle_type=data.vehicle_type.value if hasattr(data.vehicle_type, "value") else str(data.vehicle_type),
            max_payload_kg=data.max_payload_kg,
            capacity_volume_m3=data.capacity_volume_m3,
            max_wading_depth_cm=data.max_wading_depth_cm,
            fuel_consumption_per_100km=data.fuel_consumption_per_100km,
            hourly_cost_vnd=data.hourly_cost_vnd,
            operating_cost_per_km_vnd=data.operating_cost_per_km_vnd,
            current_status=data.current_status.value if hasattr(data.current_status, "value") else str(data.current_status),
            current_lat=data.current_lat,
            current_lng=data.current_lng,
        )
        self.db.add(vehicle)
        self.db.commit()
        self.db.refresh(vehicle)
        return vehicle

    def update_vehicle(self, vehicle_id: str, data: FleetVehicleUpdate) -> Optional[FleetVehicle]:
        """Update vehicle operational properties."""
        vehicle = self.get_vehicle_by_id(vehicle_id)
        if not vehicle:
            return None

        update_dict = data.model_dump(exclude_unset=True)
        for key, val in update_dict.items():
            if hasattr(val, "value"):
                setattr(vehicle, key, val.value)
            else:
                setattr(vehicle, key, val)

        self.db.commit()
        self.db.refresh(vehicle)
        return vehicle

    def delete_vehicle(self, vehicle_id: str) -> bool:
        """Delete a vehicle from the fleet."""
        vehicle = self.get_vehicle_by_id(vehicle_id)
        if not vehicle:
            return False
        self.db.delete(vehicle)
        self.db.commit()
        return True

    def check_wading_safety(self, vehicle_id: str, flood_depth_cm: float) -> Optional[WadingSafetyCheck]:
        """Evaluate vehicle safety against live water depth using empirical step curves."""
        vehicle = self.get_vehicle_by_id(vehicle_id)
        if not vehicle:
            return None

        p_stall = calculate_p_stall(flood_depth_cm, vehicle.max_wading_depth_cm)
        margin = round(vehicle.max_wading_depth_cm - flood_depth_cm, 1)

        # Policy decision rules
        if flood_depth_cm <= 20.0 and margin >= 0:
            is_safe = True
            action = "PASS"
        elif flood_depth_cm <= 30.0 and margin >= 5.0:
            is_safe = True
            action = "CAUTION_SLOW"
        elif flood_depth_cm <= vehicle.max_wading_depth_cm:
            is_safe = False
            action = "REROUTE_MANDATORY"
        else:
            is_safe = False
            action = "HOLD_AND_PROTECT"

        stall_cost = int(round(p_stall * 35000000))

        return WadingSafetyCheck(
            vehicle_id=vehicle.id,
            plate_no_hash=vehicle.plate_no_hash,
            max_wading_depth_cm=vehicle.max_wading_depth_cm,
            flood_depth_cm=flood_depth_cm,
            is_safe_to_traverse=is_safe,
            p_stall=p_stall,
            stall_recovery_cost_vnd=stall_cost,
            recommended_action=action,
            safety_margin_cm=margin,
        )

    def get_fleet_summary(self, dataset_version_id: Optional[str] = None) -> FleetSummary:
        """Aggregate high-level operational fleet metrics."""
        query = self.db.query(FleetVehicle)
        if dataset_version_id:
            query = query.filter(FleetVehicle.dataset_version_id == dataset_version_id)

        vehicles = query.all()
        total = len(vehicles)
        if total == 0:
            return FleetSummary(
                total_vehicles=0,
                available_count=0,
                in_transit_count=0,
                maintenance_count=0,
                stalled_flood_count=0,
                total_payload_kg=0.0,
                total_volume_m3=0.0,
                average_wading_depth_cm=0.0,
            )

        avail = sum(1 for v in vehicles if v.current_status == VehicleStatus.AVAILABLE.value)
        transit = sum(1 for v in vehicles if v.current_status == VehicleStatus.IN_TRANSIT.value)
        maint = sum(1 for v in vehicles if v.current_status == VehicleStatus.MAINTENANCE.value)
        stalled = sum(1 for v in vehicles if v.current_status == VehicleStatus.STALLED_FLOOD.value)
        tot_payload = sum(v.max_payload_kg for v in vehicles)
        tot_vol = sum(v.capacity_volume_m3 for v in vehicles)
        avg_wading = sum(v.max_wading_depth_cm for v in vehicles) / float(total)

        return FleetSummary(
            total_vehicles=total,
            available_count=avail,
            in_transit_count=transit,
            maintenance_count=maint,
            stalled_flood_count=stalled,
            total_payload_kg=round(tot_payload, 1),
            total_volume_m3=round(tot_vol, 1),
            average_wading_depth_cm=round(avg_wading, 1),
        )
