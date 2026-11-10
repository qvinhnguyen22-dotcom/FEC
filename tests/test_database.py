# -*- coding: utf-8 -*-
"""
Database & Entity Foundation Tests.
Validates table creation, constraints, relationships, cascades, and repository operations.
"""

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from app.models.schema import (
    Base,
    User,
    Dataset,
    DatasetVersion,
    Facility,
    RoadSegment,
    FleetVehicle,
    LogisticsOrder,
    Scenario,
    FloodPrediction,
    OptimizationRun,
    DispatchPlan,
    EconomicLedger,
    AuditLog
)
from app.repositories.base import BaseRepository
from app.repositories.user_repository import UserRepository


def test_all_17_tables_exist(db_session):
    """Verify that all 16 core entities + users table are properly registered and created."""
    inspector = inspect(db_session.bind)
    table_names = set(inspector.get_table_names())

    expected_tables = {
        "users",
        "file_assets",
        "import_batches",
        "sheet_imports",
        "datasets",
        "dataset_versions",
        "facilities",
        "road_segments",
        "fleet_vehicles",
        "logistics_orders",
        "emergency_stations",
        "scenarios",
        "flood_predictions",
        "flood_locations",
        "flood_observations",
        "optimization_runs",
        "dispatch_plans",
        "economic_ledgers",
        "audit_logs"
    }

    assert expected_tables.issubset(table_names), f"Missing tables: {expected_tables - table_names}"


def test_user_crud(db_session):
    """Test standard CRUD operations on User entity."""
    repo = UserRepository(db_session)
    
    # Create
    user = User(
        username="test_crud_user",
        email="test_crud@fec.local",
        hashed_password="fake_hashed_pw",
        full_name="Test CRUD User",
        role="ROLE_DISPATCHER"
    )
    created = repo.create(user)
    assert created.id is not None

    # Read
    fetched = repo.get_by_id(created.id)
    assert fetched is not None
    assert fetched.username == "test_crud_user"

    by_username = repo.get_by_username("test_crud_user")
    assert by_username is not None
    assert by_username.id == created.id

    # Update
    repo.update(fetched, {"full_name": "Updated Name"})
    updated = repo.get_by_id(created.id)
    assert updated.full_name == "Updated Name"

    # Delete
    deleted = repo.delete(created.id)
    assert deleted is True
    assert repo.get_by_id(created.id) is None


def test_dataset_hierarchy_and_relationships(db_session):
    """Test parent-child relational mappings and bidirectional property access."""
    # 1. Create Dataset
    dataset = Dataset(name="Test Relational Dataset", domain="LOGISTICS_Q7")
    db_session.add(dataset)
    db_session.commit()
    db_session.refresh(dataset)

    # 2. Create Dataset Version
    version = DatasetVersion(
        dataset_id=dataset.id,
        version_no=1,
        checksum_sha256="test_checksum_hash_12345",
        provenance_json='{"provenance": "[SYNTHETIC]"}'
    )
    db_session.add(version)
    db_session.commit()
    db_session.refresh(version)

    # 3. Add Facility, FleetVehicle, LogisticsOrder to Version
    facility = Facility(
        dataset_version_id=version.id,
        name="Kho Test Huỳnh Tấn Phát",
        lat=10.74,
        lng=106.73,
        inventory_value_vnd=25000000000,
        fixed_pumps=2,
        mobile_pumps_capacity=3
    )
    vehicle = FleetVehicle(
        dataset_version_id=version.id,
        plate_no_hash="59C12345_HASHED",
        vehicle_type="LIGHT_TRUCK",
        max_payload_kg=2000.0,
        max_wading_depth_cm=35.0
    )
    order = LogisticsOrder(
        dataset_version_id=version.id,
        destination_node="NODE_TEST_99",
        customer_node_code="CUST_TEST_01",
        order_value_vnd=45000000,
        deadline_hour=16.0
    )
    db_session.add_all([facility, vehicle, order])
    db_session.commit()

    # Verify bidirectional navigation
    db_session.refresh(version)
    assert len(version.facilities) == 1
    assert version.facilities[0].name == "Kho Test Huỳnh Tấn Phát"
    assert len(version.fleet_vehicles) == 1
    assert version.fleet_vehicles[0].max_wading_depth_cm == 35.0
    assert len(version.logistics_orders) == 1
    assert version.logistics_orders[0].customer_node_code == "CUST_TEST_01"


def test_optimization_run_and_economic_ledger_cascade(db_session):
    """Test 1:1 EconomicLedger and 1:N DispatchPlan relations with cascade delete."""
    dataset = Dataset(name="Scenario Relational DS", domain="LOGISTICS_Q7")
    db_session.add(dataset)
    db_session.commit()

    version = DatasetVersion(
        dataset_id=dataset.id,
        version_no=1,
        checksum_sha256="checksum_scenario_test"
    )
    db_session.add(version)
    db_session.commit()

    scenario = Scenario(
        dataset_version_id=version.id,
        name="Scenario Test Run",
        rainfall_accum_3h_mm=90.0,
        peak_tide_level_m=1.70
    )
    db_session.add(scenario)
    db_session.commit()

    # Create Optimization Run
    opt_run = OptimizationRun(
        scenario_id=scenario.id,
        solver_status="OPTIMAL",
        solve_time_ms=1240
    )
    db_session.add(opt_run)
    db_session.commit()
    db_session.refresh(opt_run)

    # Attach DispatchPlan (1:N)
    dispatch_plan = DispatchPlan(
        run_id=opt_run.id,
        vehicle_id="VEHICLE_01",
        planned_departure="15:30",
        dispatch_strategy="PRE_DISPATCH",
        route_path_json='["NODE_1", "NODE_2", "NODE_3"]'
    )
    # Attach EconomicLedger (1:1)
    ledger = EconomicLedger(
        run_id=opt_run.id,
        baseline_teel_vnd=500000000,
        optimized_teel_vnd=90000000,
        gross_avoided_loss_vnd=410000000,
        total_mitigation_cost_vnd=5000000,
        net_economic_benefit_vnd=405000000,
        roi_multiplier="81.0x",
        savings_rate_percent=82.0
    )
    db_session.add_all([dispatch_plan, ledger])
    db_session.commit()

    # Verify relationships
    db_session.refresh(opt_run)
    assert len(opt_run.dispatch_plans) == 1
    assert opt_run.economic_ledger is not None
    assert opt_run.economic_ledger.roi_multiplier == "81.0x"

    # Verify cascade delete
    run_id = opt_run.id
    db_session.delete(opt_run)
    db_session.commit()

    assert db_session.get(DispatchPlan, dispatch_plan.id) is None
    assert db_session.get(EconomicLedger, ledger.id) is None


def test_unique_constraint_dataset_version(db_session):
    """Verify that duplicate (dataset_id, version_no) triggers an IntegrityError."""
    dataset = Dataset(name="Unique Constraint Test DS")
    db_session.add(dataset)
    db_session.commit()

    v1 = DatasetVersion(dataset_id=dataset.id, version_no=1, checksum_sha256="hash_v1")
    db_session.add(v1)
    db_session.commit()

    # Duplicate version_no=1 for same dataset_id must fail
    v1_dup = DatasetVersion(dataset_id=dataset.id, version_no=1, checksum_sha256="hash_v1_dup")
    db_session.add(v1_dup)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
