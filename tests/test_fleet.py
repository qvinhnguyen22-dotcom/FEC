# -*- coding: utf-8 -*-
"""Tests for Fleet Management Operations (F04/F05 Fleet Service & API)."""

import pytest
from app.models.schema import FleetVehicle, Dataset, DatasetVersion
from app.schemas.fleet import VehicleStatus, VehicleType


@pytest.fixture
def test_dataset_version(db_session):
    """Create a minimal dataset version for fleet tests."""
    ds = Dataset(name="Fleet Test DS", domain="LOGISTICS_Q7")
    db_session.add(ds)
    db_session.commit()

    ver = DatasetVersion(
        dataset_id=ds.id,
        version_no=1,
        checksum_sha256="checksum_fleet_test",
        provenance_json='{"source": "test"}'
    )
    db_session.add(ver)
    db_session.commit()
    db_session.refresh(ver)
    return ver


def test_create_vehicle_with_pii_hashing(client, admin_token, test_dataset_version):
    """Verify vehicle creation automatically hashes raw license plates (Decree 13/2023)."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    payload = {
        "dataset_version_id": test_dataset_version.id,
        "license_plate": "59C-123.45",
        "vehicle_type": "LIGHT_TRUCK",
        "max_payload_kg": 1500.0,
        "capacity_volume_m3": 9.0,
        "max_wading_depth_cm": 35.0,
        "fuel_consumption_per_100km": 11.5,
        "hourly_cost_vnd": 150000,
        "operating_cost_per_km_vnd": 12000,
        "current_status": "AVAILABLE",
        "current_lat": 10.7325,
        "current_lng": 106.7215
    }
    response = client.post("/api/v1/fleet", json=payload, headers=headers)
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["plate_no_hash"] is not None
    assert "59C-123.45" not in data["plate_no_hash"]  # Never expose raw PII
    assert len(data["plate_no_hash"]) == 16
    assert data["max_payload_kg"] == 1500.0
    assert data["capacity_volume_m3"] == 9.0


def test_list_and_filter_vehicles(client, admin_token, test_dataset_version, db_session):
    """Test vehicle query by status and vehicle type."""
    v1 = FleetVehicle(
        dataset_version_id=test_dataset_version.id,
        plate_no_hash="hash_v1",
        vehicle_type="LIGHT_TRUCK",
        max_payload_kg=1500.0,
        max_wading_depth_cm=35.0,
        current_status="AVAILABLE"
    )
    v2 = FleetVehicle(
        dataset_version_id=test_dataset_version.id,
        plate_no_hash="hash_v2",
        vehicle_type="VAN",
        max_payload_kg=800.0,
        max_wading_depth_cm=25.0,
        current_status="IN_TRANSIT"
    )
    db_session.add_all([v1, v2])
    db_session.commit()

    # Query all
    resp = client.get(f"/api/v1/fleet?dataset_version_id={test_dataset_version.id}")
    assert resp.status_code == 200
    assert len(resp.json()["data"]["items"]) == 2

    # Filter by status
    resp_avail = client.get(f"/api/v1/fleet?dataset_version_id={test_dataset_version.id}&status=AVAILABLE")
    assert resp_avail.status_code == 200
    items = resp_avail.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["current_status"] == "AVAILABLE"

    # Filter by vehicle type
    resp_van = client.get(f"/api/v1/fleet?dataset_version_id={test_dataset_version.id}&vehicle_type=VAN")
    assert resp_van.status_code == 200
    items = resp_van.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["vehicle_type"] == "VAN"


def test_update_vehicle_status_and_location(client, dispatcher_token, test_dataset_version, db_session):
    """Test updating vehicle operational state."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    v = FleetVehicle(
        dataset_version_id=test_dataset_version.id,
        plate_no_hash="hash_v_update",
        vehicle_type="LIGHT_TRUCK",
        max_payload_kg=1500.0,
        max_wading_depth_cm=35.0,
        current_status="AVAILABLE",
        current_lat=10.73,
        current_lng=106.72
    )
    db_session.add(v)
    db_session.commit()

    update_payload = {
        "current_status": "STALLED_FLOOD",
        "current_lat": 10.7450,
        "current_lng": 106.7350
    }
    resp = client.put(f"/api/v1/fleet/{v.id}", json=update_payload, headers=headers)
    assert resp.status_code == 200
    updated = resp.json()["data"]
    assert updated["current_status"] == "STALLED_FLOOD"
    assert updated["current_lat"] == 10.7450


def test_wading_safety_check_policy_levels(client, test_dataset_version, db_session):
    """Verify empirical wading safety check recommendations against flood depth."""
    v = FleetVehicle(
        dataset_version_id=test_dataset_version.id,
        plate_no_hash="hash_wading_test",
        vehicle_type="LIGHT_TRUCK",
        max_payload_kg=1500.0,
        max_wading_depth_cm=35.0,
        current_status="AVAILABLE"
    )
    db_session.add(v)
    db_session.commit()

    # Level 1: depth 10cm (Under ground clearance) -> PASS
    r1 = client.get(f"/api/v1/fleet/{v.id}/wading-check?flood_depth_cm=10.0")
    assert r1.status_code == 200
    d1 = r1.json()["data"]
    assert d1["is_safe_to_traverse"] is True
    assert d1["recommended_action"] == "PASS"
    assert d1["p_stall"] == 0.0

    # Level 2: depth 25cm (Wake wave risk) -> CAUTION_SLOW
    r2 = client.get(f"/api/v1/fleet/{v.id}/wading-check?flood_depth_cm=25.0")
    assert r2.status_code == 200
    d2 = r2.json()["data"]
    assert d2["is_safe_to_traverse"] is True
    assert d2["recommended_action"] == "CAUTION_SLOW"
    assert d2["p_stall"] == 0.15

    # Level 3: depth 32cm (Manifold risk, close to 35cm limit) -> REROUTE_MANDATORY
    r3 = client.get(f"/api/v1/fleet/{v.id}/wading-check?flood_depth_cm=32.0")
    assert r3.status_code == 200
    d3 = r3.json()["data"]
    assert d3["is_safe_to_traverse"] is False
    assert d3["recommended_action"] == "REROUTE_MANDATORY"
    assert d3["p_stall"] == 0.85

    # Level 4: depth 38cm (Exceeds wading capacity) -> HOLD_AND_PROTECT
    r4 = client.get(f"/api/v1/fleet/{v.id}/wading-check?flood_depth_cm=38.0")
    assert r4.status_code == 200
    d4 = r4.json()["data"]
    assert d4["is_safe_to_traverse"] is False
    assert d4["recommended_action"] == "HOLD_AND_PROTECT"
    assert d4["p_stall"] == 1.0
    assert d4["stall_recovery_cost_vnd"] == 35000000


def test_fleet_summary_aggregation(client, test_dataset_version, db_session):
    """Verify fleet capacity and availability aggregation."""
    v1 = FleetVehicle(
        dataset_version_id=test_dataset_version.id,
        plate_no_hash="hash_sum1",
        vehicle_type="LIGHT_TRUCK",
        max_payload_kg=1500.0,
        capacity_volume_m3=8.0,
        max_wading_depth_cm=35.0,
        current_status="AVAILABLE"
    )
    v2 = FleetVehicle(
        dataset_version_id=test_dataset_version.id,
        plate_no_hash="hash_sum2",
        vehicle_type="MEDIUM_TRUCK",
        max_payload_kg=3500.0,
        capacity_volume_m3=16.0,
        max_wading_depth_cm=45.0,
        current_status="IN_TRANSIT"
    )
    db_session.add_all([v1, v2])
    db_session.commit()

    resp = client.get(f"/api/v1/fleet/summary?dataset_version_id={test_dataset_version.id}")
    assert resp.status_code == 200
    summary = resp.json()["data"]
    assert summary["total_vehicles"] == 2
    assert summary["available_count"] == 1
    assert summary["in_transit_count"] == 1
    assert summary["total_payload_kg"] == 5000.0
    assert summary["total_volume_m3"] == 24.0
    assert summary["average_wading_depth_cm"] == 40.0
