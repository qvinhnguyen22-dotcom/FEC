# -*- coding: utf-8 -*-
"""Tests for Logistics Orders Operations (F04/F03 Orders Service & API)."""

import pytest
from app.models.schema import LogisticsOrder, Dataset, DatasetVersion
from app.schemas.orders import OrderStatus, OrderPriority


@pytest.fixture
def test_dataset_version(db_session):
    """Create a minimal dataset version for orders tests."""
    ds = Dataset(name="Orders Test DS", domain="LOGISTICS_Q7")
    db_session.add(ds)
    db_session.commit()

    ver = DatasetVersion(
        dataset_id=ds.id,
        version_no=1,
        checksum_sha256="checksum_orders_test",
        provenance_json='{"source": "test"}'
    )
    db_session.add(ver)
    db_session.commit()
    db_session.refresh(ver)
    return ver


def test_create_order_with_customer_pseudonymization(client, admin_token, test_dataset_version):
    """Verify order creation pseudonymizes customer name to CUST_XXXX format (Decree 13/2023)."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    payload = {
        "dataset_version_id": test_dataset_version.id,
        "destination_node": "NODE_Q7_LOTTE",
        "customer_name": "Công Ty TNHH Phân Phối Sài Gòn",
        "order_value_vnd": 25000000,
        "deadline_hour": 11.5,
        "sla_penalty_rate_vnd_per_hour": 600000,
        "priority": "CRITICAL",
        "delivery_lat": 10.7530,
        "delivery_lng": 106.7050,
        "time_window_start_hour": 8.0,
        "time_window_end_hour": 11.5,
        "order_status": "PENDING",
        "weight_kg": 200.0,
        "volume_m3": 1.5
    }
    response = client.post("/api/v1/orders", json=payload, headers=headers)
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["customer_node_code"].startswith("CUST_")
    assert "Sài Gòn" not in data["customer_node_code"]
    assert data["order_value_vnd"] == 25000000
    assert data["priority"] == "CRITICAL"


def test_list_and_filter_orders(client, admin_token, test_dataset_version, db_session):
    """Test orders filtering by status and priority."""
    o1 = LogisticsOrder(
        dataset_version_id=test_dataset_version.id,
        destination_node="NODE_1",
        customer_node_code="CUST_001",
        order_value_vnd=10000000,
        deadline_hour=11.0,
        priority="CRITICAL",
        order_status="PENDING"
    )
    o2 = LogisticsOrder(
        dataset_version_id=test_dataset_version.id,
        destination_node="NODE_2",
        customer_node_code="CUST_002",
        order_value_vnd=5000000,
        deadline_hour=14.0,
        priority="NORMAL",
        order_status="DELIVERED"
    )
    db_session.add_all([o1, o2])
    db_session.commit()

    # List all
    resp = client.get(f"/api/v1/orders?dataset_version_id={test_dataset_version.id}")
    assert resp.status_code == 200
    assert len(resp.json()["data"]["items"]) == 2

    # Filter by priority
    resp_crit = client.get(f"/api/v1/orders?dataset_version_id={test_dataset_version.id}&priority=CRITICAL")
    assert resp_crit.status_code == 200
    items = resp_crit.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["priority"] == "CRITICAL"

    # Filter by status
    resp_deliv = client.get(f"/api/v1/orders?dataset_version_id={test_dataset_version.id}&status=DELIVERED")
    assert resp_deliv.status_code == 200
    items = resp_deliv.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["order_status"] == "DELIVERED"


def test_update_order_lifecycle_and_sla(client, dispatcher_token, test_dataset_version, db_session):
    """Test order lifecycle progression and SLA adjustment."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    o = LogisticsOrder(
        dataset_version_id=test_dataset_version.id,
        destination_node="NODE_LIFECYCLE",
        customer_node_code="CUST_LIFE",
        order_value_vnd=12000000,
        deadline_hour=10.0,
        sla_penalty_rate_vnd_per_hour=500000,
        order_status="PENDING"
    )
    db_session.add(o)
    db_session.commit()

    update_payload = {
        "order_status": "DELAYED",
        "deadline_hour": 12.0
    }
    resp = client.put(f"/api/v1/orders/{o.id}", json=update_payload, headers=headers)
    assert resp.status_code == 200
    updated = resp.json()["data"]
    assert updated["order_status"] == "DELAYED"
    assert updated["deadline_hour"] == 12.0


def test_orders_summary_metrics(client, test_dataset_version, db_session):
    """Verify aggregated order metrics, revenue and SLA risk calculation."""
    o1 = LogisticsOrder(
        dataset_version_id=test_dataset_version.id,
        destination_node="N1",
        customer_node_code="C1",
        order_value_vnd=20000000,
        deadline_hour=10.0,
        sla_penalty_rate_vnd_per_hour=500000,
        priority="CRITICAL",
        order_status="DELAYED",
        weight_kg=100.0,
        volume_m3=1.0
    )
    o2 = LogisticsOrder(
        dataset_version_id=test_dataset_version.id,
        destination_node="N2",
        customer_node_code="C2",
        order_value_vnd=30000000,
        deadline_hour=11.0,
        sla_penalty_rate_vnd_per_hour=600000,
        priority="HIGH",
        order_status="DELIVERED",
        weight_kg=150.0,
        volume_m3=1.5
    )
    db_session.add_all([o1, o2])
    db_session.commit()

    resp = client.get(f"/api/v1/orders/summary?dataset_version_id={test_dataset_version.id}")
    assert resp.status_code == 200
    summary = resp.json()["data"]
    assert summary["total_orders"] == 2
    assert summary["total_revenue_vnd"] == 50000000
    assert summary["delayed_count"] == 1
    assert summary["delivered_count"] == 1
    assert summary["critical_priority_count"] == 1
    assert summary["potential_sla_penalty_vnd"] == 500000
    assert summary["total_weight_kg"] == 250.0
    assert summary["total_volume_m3"] == 2.5
