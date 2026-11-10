# -*- coding: utf-8 -*-
"""Comprehensive Tests for Economic Loss Engine (F03).

Validates:
1. Microeconomic mathematical formulas (TEEL, NEB, ROI, Depth-Damage, Hydro-lock).
2. District 7 audited benchmark case (20/10/2023) mathematical fidelity (186.2M vs 34.4M).
3. Managerial economics rules (Rule 1: no double counting, Rule 2: cash flow, Rule 3: contribution margin).
4. Boundary and abnormal conditions (division by zero, negative inputs, extreme values).
5. Live integration with Fleet, Orders, Facility, and Ledger database tables.
"""

import pytest
from app.services.economic_engine.formulas import (
    calculate_p_stall,
    calculate_depth_damage_rate,
    calculate_fuel_cost,
    calculate_sla_delay_penalty,
    calculate_stall_expected_loss,
    calculate_logistics_loss,
    calculate_inventory_loss,
    calculate_opportunity_loss,
    calculate_teel,
    calculate_mitigation_cost,
    calculate_gross_avoided_loss,
    calculate_neb,
    calculate_roi_multiplier,
    calculate_savings_rates,
)
from app.models.schema import Dataset, DatasetVersion, FleetVehicle, LogisticsOrder, Facility, Scenario


# ==============================================================================
# 1. PURE MATHEMATICAL UNIT TESTS
# ==============================================================================

def test_p_stall_empirical_step_function():
    """Verify empirical step function P(stall | depth) against Section 6.2.1."""
    # Under 20 cm -> 0.0 (below ground clearance)
    assert calculate_p_stall(0.0) == 0.0
    assert calculate_p_stall(15.0) == 0.0
    assert calculate_p_stall(20.0) == 0.0

    # 20 cm < depth <= 30 cm -> 0.15 (wake waves)
    assert calculate_p_stall(20.1) == 0.15
    assert calculate_p_stall(25.0) == 0.15
    assert calculate_p_stall(30.0) == 0.15

    # 30 cm < depth <= 40 cm -> 0.85 (manifold risk)
    assert calculate_p_stall(30.1) == 0.85
    assert calculate_p_stall(35.0) == 0.85
    assert calculate_p_stall(40.0) == 0.85

    # depth > 40 cm -> 1.00 (engine flooded)
    assert calculate_p_stall(40.1) == 1.0
    assert calculate_p_stall(60.0) == 1.0

    # Physical vehicle wading capacity override
    assert calculate_p_stall(32.0, max_wading_depth_cm=30.0) == 1.0  # Exceeded vehicle limit
    assert calculate_p_stall(28.0, max_wading_depth_cm=30.0) >= 0.85  # Within 5cm of limit


def test_depth_damage_curve_pallet_protection():
    """Verify warehouse asset damage curve Phi(d) against Section 6.2.2."""
    # Standard 15cm pallet protection
    assert calculate_depth_damage_rate(0.0) == 0.0
    assert calculate_depth_damage_rate(10.0) == 0.0
    assert calculate_depth_damage_rate(15.0) == 0.0

    # 15 < d <= 30 cm: 15% to 30% damage
    rate_20 = calculate_depth_damage_rate(20.0)
    assert 0.15 <= rate_20 <= 0.30
    assert abs(rate_20 - 0.20) < 0.01  # At 20cm, rate is exactly 20%

    rate_30 = calculate_depth_damage_rate(30.0)
    assert abs(rate_30 - 0.30) < 0.01

    # 30 < d <= 45 cm: 70% to 80% damage
    rate_37_5 = calculate_depth_damage_rate(37.5)
    assert abs(rate_37_5 - 0.75) < 0.01

    # d > 45 cm: 100% loss
    assert calculate_depth_damage_rate(50.0) == 1.0
    assert calculate_depth_damage_rate(100.0) == 1.0


def test_fuel_and_sla_cost_formulas():
    """Verify extra fuel detour and SLA breach penalty computations."""
    # Extra fuel: 100km * 11.5L/100km * 22,500đ/L = 258,750đ
    fuel_cost = calculate_fuel_cost(100.0, 11.5, 22500)
    assert fuel_cost == 258750

    # SLA delay: 5 orders * 2,000,000đ flat + 4 hours * 500,000đ/h = 12,000,000đ
    sla_cost = calculate_sla_delay_penalty(
        delayed_orders_count=5,
        total_delay_hours=4.0,
        hourly_rate_vnd=500000,
        flat_contract_penalty_per_order_vnd=2000000
    )
    assert sla_cost == 12000000


def test_opportunity_loss_managerial_rule_3():
    """Verify Rule 3: Cancelled orders forfeit Contribution Margin (25%), not gross revenue."""
    gross_rev = 100000000  # 100M VND
    rev, lost_profit = calculate_opportunity_loss(gross_rev, contribution_margin_rate=0.25)
    assert rev == 100000000
    assert lost_profit == 25000000  # Only 25M is economic loss


def test_district_7_audited_benchmark_exact_match():
    """Verify 100% arithmetic fidelity for District 7 benchmark in Section 6.4."""
    # 1. Baseline:
    # 4 stalls @ 35M = 140M
    # 14 SLA delays @ 2M = 28M
    # Inventory loss @ 20% on 91M = 18.2M
    # Total = 186.2M
    base_stall = calculate_stall_expected_loss(4, 35000000)
    base_sla = calculate_sla_delay_penalty(14, 0.0, 500000, 2000000)
    base_log = calculate_logistics_loss(0, base_sla, base_stall)
    base_inv = 18200000
    base_teel = calculate_teel(base_log, base_inv, 0)
    assert base_teel == 186200000

    # 2. Optimized:
    # 0 stalls = 0
    # 2 SLA delays @ 2M = 4M
    # Extra detour fuel = 30.4M
    # 0 inventory loss = 0
    # Total = 34.4M
    opt_stall = calculate_stall_expected_loss(0, 35000000)
    opt_sla = calculate_sla_delay_penalty(2, 0.0, 500000, 2000000)
    opt_fuel = 30400000
    opt_log = calculate_logistics_loss(opt_fuel, opt_sla, opt_stall)
    opt_teel = calculate_teel(opt_log, 0, 0)
    assert opt_teel == 34400000

    # 3. Avoided Loss: 186.2M - 34.4M = 151.8M
    avoided = calculate_gross_avoided_loss(base_teel, opt_teel)
    assert avoided == 151800000

    # 4. Mitigation Cost:
    # 2 pumps * 5h * 3L/h * 22,500 = 675,000đ
    # 4 workers * 4h * 65,000 = 1,040,000đ
    # Total = 1,715,000đ
    _, _, _, mit_cost = calculate_mitigation_cost(2, 5.0, 3.0, 22500, 4, 4.0, 65000, 0)
    assert mit_cost == 1715000

    # 5. NEB: 151.8M - 1.715M = 150.085M
    neb = calculate_neb(avoided, mit_cost)
    assert neb == 150085000

    # 6. Savings Rates and ROI Multiplier:
    gross_rate, net_rate = calculate_savings_rates(base_teel, avoided, neb)
    assert abs(gross_rate - 81.525) < 0.01
    assert abs(net_rate - 80.604) < 0.01

    roi_val, roi_str = calculate_roi_multiplier(avoided, mit_cost)
    assert roi_str == "88.5x"
    assert abs(roi_val - 88.513) < 0.01


# ==============================================================================
# 2. BOUNDARY & ABNORMAL CONDITIONS
# ==============================================================================

def test_zero_mitigation_cost_roi_protection():
    """Verify that zero mitigation cost does not cause division by zero."""
    avoided = 50000000
    mit_cost = 0
    roi_val, roi_str = calculate_roi_multiplier(avoided, mit_cost)
    assert roi_val is None
    assert "Zero Cost" in roi_str


def test_zero_baseline_teel_protection():
    """Verify that zero baseline loss results in 0% savings rate safely."""
    gross_rate, net_rate = calculate_savings_rates(0, 0, 0)
    assert gross_rate == 0.0
    assert net_rate == 0.0


def test_negative_inputs_clamping():
    """Verify negative distances or water depths clamp safely to 0."""
    assert calculate_fuel_cost(-50.0) == 0
    assert calculate_p_stall(-10.0) == 0.0
    loss, rate = calculate_inventory_loss(-5.0, 10000000)
    assert loss == 0
    assert rate == 0.0


# ==============================================================================
# 3. API ENDPOINTS & INTEGRATION TESTS
# ==============================================================================

def test_teel_direct_calculation_endpoint(client):
    """Test POST /api/v1/economics/teel."""
    payload = {
        "fuel": {"distance_km": 50.0, "fuel_consumption_per_100km": 11.5, "diesel_price_vnd": 22500},
        "sla": {"delayed_orders_count": 3, "total_delay_hours": 1.5, "hourly_penalty_rate_vnd": 500000, "flat_contract_penalty_per_order_vnd": 1000000},
        "stall": {"stalled_vehicles_count": 1, "recovery_cost_per_vehicle_vnd": 35000000},
        "inventory": {"warehouse_name": "Kho B", "water_depth_cm": 20.0, "ground_inventory_value_vnd": 50000000, "pallet_height_cm": 15.0},
        "opportunity": {"cancelled_orders_count": 1, "cancelled_orders_gross_revenue_vnd": 20000000, "contribution_margin_rate": 0.25}
    }
    resp = client.post("/api/v1/economics/teel", json=payload)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total_teel_vnd"] > 0
    assert data["c_logistics"]["total_c_logistics_vnd"] > 0
    assert data["c_inventory"]["inventory_loss_vnd"] == 10000000  # 20% of 50M
    assert data["c_opportunity"]["lost_profit_opportunity_vnd"] == 5000000  # 25% of 20M


def test_scenario_comparison_endpoint(client):
    """Test POST /api/v1/economics/compare."""
    payload = {
        "scenario_name": "Test Scenario Comparison",
        "baseline": {
            "fuel": {"distance_km": 0.0},
            "sla": {"delayed_orders_count": 10, "flat_contract_penalty_per_order_vnd": 2000000},
            "stall": {"stalled_vehicles_count": 2, "recovery_cost_per_vehicle_vnd": 35000000},
            "inventory": {"water_depth_cm": 30.0, "ground_inventory_value_vnd": 100000000, "pallet_height_cm": 15.0},
            "opportunity": {"cancelled_orders_gross_revenue_vnd": 0}
        },
        "optimized": {
            "fuel": {"distance_km": 100.0, "fuel_consumption_per_100km": 11.5, "diesel_price_vnd": 22500},
            "sla": {"delayed_orders_count": 1, "flat_contract_penalty_per_order_vnd": 2000000},
            "stall": {"stalled_vehicles_count": 0},
            "inventory": {"water_depth_cm": 0.0, "ground_inventory_value_vnd": 100000000},
            "opportunity": {"cancelled_orders_gross_revenue_vnd": 0}
        },
        "mitigation": {
            "pump_count": 2,
            "pump_operating_hours": 4.0,
            "pump_fuel_consumption_l_per_h": 3.0,
            "diesel_price_vnd": 22500,
            "worker_count": 2,
            "worker_overtime_hours": 4.0,
            "worker_hourly_overtime_wage_vnd": 65000
        }
    }
    resp = client.post("/api/v1/economics/compare", json=payload)
    assert resp.status_code == 200
    comp = resp.json()["data"]
    assert comp["baseline_teel_vnd"] > comp["optimized_teel_vnd"]
    assert comp["gross_avoided_loss_vnd"] > 0
    assert comp["net_economic_benefit_vnd"] > 0
    assert comp["gross_savings_rate_percent"] > 0.0
    assert "x" in comp["roi_multiplier"]


def test_district7_benchmark_endpoint(client):
    """Test GET /api/v1/economics/q7-benchmark to verify audited numbers."""
    resp = client.get("/api/v1/economics/q7-benchmark")
    assert resp.status_code == 200
    d = resp.json()["data"]
    assert d["baseline_teel_vnd"] == 186200000
    assert d["optimized_teel_vnd"] == 34400000
    assert d["gross_avoided_loss_vnd"] == 151800000
    assert d["total_mitigation_cost_vnd"] == 1715000
    assert d["net_economic_benefit_vnd"] == 150085000
    assert d["roi_multiplier"] == "88.5x"
    assert abs(d["gross_savings_rate_percent"] - 81.525) < 0.01
    assert abs(d["net_savings_rate_percent"] - 80.604) < 0.01


def test_evaluate_dataset_economics_with_db_persistence(client, cfo_token, db_session):
    """Test POST /api/v1/economics/evaluate-dataset by integrating real entities."""
    headers = {"Authorization": f"Bearer {cfo_token}"}

    # Setup relational dataset
    ds = Dataset(name="Integrated Economic Test DS", domain="LOGISTICS_Q7")
    db_session.add(ds)
    db_session.commit()

    ver = DatasetVersion(
        dataset_id=ds.id,
        version_no=1,
        checksum_sha256="checksum_econ_integ",
        provenance_json='{"source": "test"}'
    )
    db_session.add(ver)
    db_session.commit()

    # Add vehicles
    v1 = FleetVehicle(
        dataset_version_id=ver.id,
        plate_no_hash="v_hash_01",
        vehicle_type="LIGHT_TRUCK",
        max_payload_kg=1500.0,
        max_wading_depth_cm=35.0
    )
    v2 = FleetVehicle(
        dataset_version_id=ver.id,
        plate_no_hash="v_hash_02",
        vehicle_type="LIGHT_TRUCK",
        max_payload_kg=1500.0,
        max_wading_depth_cm=30.0
    )
    # Add orders
    o1 = LogisticsOrder(
        dataset_version_id=ver.id,
        destination_node="N1",
        customer_node_code="C1",
        order_value_vnd=30000000,
        deadline_hour=10.0,
        priority="CRITICAL"
    )
    o2 = LogisticsOrder(
        dataset_version_id=ver.id,
        destination_node="N2",
        customer_node_code="C2",
        order_value_vnd=15000000,
        deadline_hour=11.0,
        priority="NORMAL"
    )
    # Add facility
    fac = Facility(
        dataset_version_id=ver.id,
        name="Depot Test",
        lat=10.73,
        lng=106.72,
        inventory_value_vnd=100000000,
        fixed_pumps=1,
        mobile_pumps_capacity=2
    )
    db_session.add_all([v1, v2, o1, o2, fac])
    db_session.commit()

    # Call evaluate-dataset endpoint
    resp = client.post(
        f"/api/v1/economics/evaluate-dataset?dataset_version_id={ver.id}&persist=true",
        headers=headers
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["baseline_teel_vnd"] > 0
    assert data["gross_avoided_loss_vnd"] > 0
    assert data["net_economic_benefit_vnd"] > 0

    # Verify ledger was persisted in database
    ledgers_resp = client.get(f"/api/v1/economics/ledgers?dataset_version_id={ver.id}")
    assert ledgers_resp.status_code == 200
    items = ledgers_resp.json()["data"]["items"]
    assert len(items) >= 1
    assert items[0]["baseline_teel_vnd"] == data["baseline_teel_vnd"]
