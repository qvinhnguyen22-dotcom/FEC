# -*- coding: utf-8 -*-
"""
Pytest Test Suite for Phase 3 — F01 Data Center & Data Quality Module.
Tests File Ingestion, Profiling, Mapping, 4-Tier Validation, PII Anonymization, and Dataset Registry.
"""

import os
import io
import pytest
from app.models.schema import Dataset, DatasetVersion, FleetVehicle, LogisticsOrder, Facility


SAMPLE_EXCEL_PATH = "C:/FEC_PROJECT/sample_data/q7_logistics_enterprise_7sheets.xlsx"
SAMPLE_CSV_PATH = "C:/FEC_PROJECT/sample_data/sample_facilities.csv"
INVALID_CSV_PATH = "C:/FEC_PROJECT/sample_data/invalid_sample_fleet.csv"


@pytest.fixture(autouse=True)
def _authenticate_datacenter_tests(auth_client):
    return auth_client



def test_target_schemas_endpoint(client):
    """Verify standard 7-sheet schemas definition endpoint."""
    resp = client.get("/api/v1/data/schemas/targets")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    schemas = data["data"]
    assert "facilities" in schemas
    assert "fleet" in schemas
    assert "orders" in schemas
    assert "nodes" in schemas
    assert "edges" in schemas
    assert "emergency_resources" in schemas
    assert "flood_history" in schemas


def test_download_sample_template(client):
    """Verify download of official 7-sheet Excel template."""
    resp = client.get("/api/v1/data/sample-templates/download")
    assert resp.status_code == 200
    assert "spreadsheetml" in resp.headers["content-type"]
    assert len(resp.content) > 1000


def test_upload_invalid_extension(client):
    """Uploading unsupported file format (.txt) must return 422."""
    fake_file = io.BytesIO(b"Hello world invalid content")
    resp = client.post(
        "/api/v1/data/imports",
        files={"file": ("malicious.txt", fake_file, "text/plain")}
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["status"] == "ERROR"
    assert "không được hỗ trợ" in body["error"]["message"]


def test_upload_empty_file(client):
    """Uploading empty 0-byte file must return 422."""
    empty_file = io.BytesIO(b"")
    resp = client.post(
        "/api/v1/data/imports",
        files={"file": ("empty.csv", empty_file, "text/csv")}
    )
    assert resp.status_code == 422
    body = resp.json()
    assert "rỗng" in body["error"]["message"]


def test_valid_excel_7sheets_upload_and_profiling(client):
    """Test full upload and profiling of realistic 7-sheet Excel file."""
    assert os.path.exists(SAMPLE_EXCEL_PATH), "Sample Excel template must exist"

    with open(SAMPLE_EXCEL_PATH, "rb") as f:
        file_bytes = f.read()

    resp = client.post(
        "/api/v1/data/imports",
        files={"file": ("q7_logistics_enterprise_7sheets.xlsx", io.BytesIO(file_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "success"
    data = body["data"]

    assert data["batch_id"] is not None
    assert data["status"] == "PROFILED"
    assert data["total_sheets"] == 7
    assert len(data["checksum_sha256"]) == 64  # Hex SHA-256

    # Verify profiling across sheets
    sheet_names = [s["sheet_name"] for s in data["sheets"]]
    assert "facilities" in sheet_names
    assert "fleet" in sheet_names
    assert "orders" in sheet_names

    # Check fleet sheet profiling
    fleet_sheet = next(s for s in data["sheets"] if s["sheet_name"] == "fleet")
    assert fleet_sheet["detected_sheet_type"] == "fleet"
    assert fleet_sheet["row_count"] == 6
    assert fleet_sheet["duplicate_row_count"] == 0
    assert len(fleet_sheet["columns"]) >= 5
    assert len(fleet_sheet["sample_rows"]) == 5


def test_valid_csv_upload_and_profiling(client):
    """Test CSV file ingestion and profiling."""
    with open(SAMPLE_CSV_PATH, "rb") as f:
        csv_bytes = f.read()

    resp = client.post(
        "/api/v1/data/imports",
        files={"file": ("sample_facilities.csv", io.BytesIO(csv_bytes), "text/csv")}
    )
    assert resp.status_code == 201
    body = resp.json()
    data = body["data"]
    assert data["total_sheets"] == 1
    assert data["sheets"][0]["detected_sheet_type"] == "facilities"
    assert data["sheets"][0]["row_count"] == 4


def test_mapping_and_4tier_validation_flow(client):
    """Test mapping update and executing 4-tier validation."""
    with open(SAMPLE_EXCEL_PATH, "rb") as f:
        file_bytes = f.read()

    up_resp = client.post(
        "/api/v1/data/imports",
        files={"file": ("test_flow.xlsx", io.BytesIO(file_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    )
    batch_id = up_resp.json()["data"]["batch_id"]

    # 1. Update mapping
    mapping_payload = {
        "mappings": [
            {
                "sheet_name": "facilities",
                "target_sheet_type": "facilities",
                "column_mapping": {
                    "name": "ten_kho",
                    "lat": "vi_do",
                    "lng": "kinh_do",
                    "ground_elevation_offset_cm": "cot_nen_cm",
                    "inventory_value_vnd": "gia_tri_kho",
                    "fixed_pumps": "may_bom_co_dinh",
                    "mobile_pumps_capacity": "suc_chua_may_bom"
                }
            },
            {
                "sheet_name": "fleet",
                "target_sheet_type": "fleet",
                "column_mapping": {
                    "license_plate": "bien_so_xe",
                    "vehicle_type": "loai_xe",
                    "max_payload_kg": "tai_trong_kg",
                    "max_wading_depth_cm": "nguong_ngap_cm",
                    "fuel_consumption_per_100km": "tieu_hao_xang",
                    "hourly_cost_vnd": "chi_phi_gio"
                }
            },
            {
                "sheet_name": "orders",
                "target_sheet_type": "orders",
                "column_mapping": {
                    "destination_node": "diem_giao",
                    "customer_name": "ten_khach_hang",
                    "order_value_vnd": "gia_tri_don",
                    "deadline_hour": "gio_giao_hen",
                    "sla_penalty_rate_vnd_per_hour": "don_gia_phat"
                }
            }
        ]
    }

    map_resp = client.put(f"/api/v1/data/imports/{batch_id}/mapping", json=mapping_payload)
    assert map_resp.status_code == 200
    assert map_resp.json()["data"]["status"] == "MAPPED"

    # 2. Run 4-Tier Validation
    val_resp = client.post(f"/api/v1/data/imports/{batch_id}/validate")
    assert val_resp.status_code == 200
    val_data = val_resp.json()["data"]

    assert val_data["overall_status"] in ["VALID", "WARNING"]
    assert val_data["overall_quality_score"] >= 90.0
    assert val_data["kpi6_clean_data_target_met"] is True


def test_4tier_validation_catches_anomalies(client):
    """Test that Tier 4 correctly detects negative costs and impossible wading depth."""
    with open(INVALID_CSV_PATH, "rb") as f:
        file_bytes = f.read()

    up_resp = client.post(
        "/api/v1/data/imports",
        files={"file": ("invalid_sample_fleet.csv", io.BytesIO(file_bytes), "text/csv")}
    )
    batch_id = up_resp.json()["data"]["batch_id"]

    # Map to fleet
    map_payload = {
        "mappings": [
            {
                "sheet_name": "invalid_sample_fleet",
                "target_sheet_type": "fleet",
                "column_mapping": {
                    "license_plate": "bien_so_xe",
                    "max_wading_depth_cm": "nguong_ngap_cm",
                    "hourly_cost_vnd": "chi_phi_gio"
                }
            }
        ]
    }
    client.put(f"/api/v1/data/imports/{batch_id}/mapping", json=map_payload)

    # Validate
    val_resp = client.post(f"/api/v1/data/imports/{batch_id}/validate")
    assert val_resp.status_code == 200
    val_data = val_resp.json()["data"]

    # Both rows in invalid_sample_fleet have anomalies
    sheet_res = val_data["sheet_results"][0]
    assert sheet_res["rejected_rows"] > 0
    rule_names = [e["rule_name"] for e in sheet_res["errors_sample"]]
    assert "PHYSICAL_WADING_DEPTH_ANOMALY" in rule_names or "NEGATIVE_COST_VIOLATION" in rule_names


def test_commit_dataset_registry_and_pii_anonymization(client, db_session):
    """
    Test committing a validated batch into Dataset Version Registry.
    Verifies Decree 13 PII compliance:
    - Raw plates are hashed with SHA-256 into plate_no_hash.
    - Customer names are masked into customer_node_code.
    """
    with open(SAMPLE_EXCEL_PATH, "rb") as f:
        file_bytes = f.read()

    up_resp = client.post(
        "/api/v1/data/imports",
        files={"file": ("commit_test.xlsx", io.BytesIO(file_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    )
    batch_id = up_resp.json()["data"]["batch_id"]

    # Validate
    client.post(f"/api/v1/data/imports/{batch_id}/validate")

    # Commit to Registry
    commit_payload = {
        "batch_id": batch_id,
        "dataset_name": "Bộ Dữ Liệu Logistics Q7 Nghiệm Thu",
        "domain": "LOGISTICS_Q7",
        "provenance_tag": "[OBSERVED]"
    }
    com_resp = client.post("/api/v1/data/datasets", json=commit_payload)
    assert com_resp.status_code == 201
    com_data = com_resp.json()["data"]

    assert com_data["dataset_id"] is not None
    assert com_data["version_no"] >= 1
    assert len(com_data["checksum_sha256"]) == 64
    assert com_data["facilities_count"] >= 4
    assert com_data["vehicles_count"] >= 6
    assert com_data["orders_count"] >= 8

    # Query DB to check PII Anonymization
    v_id = com_data["version_id"]
    vehicles = db_session.query(FleetVehicle).filter(FleetVehicle.dataset_version_id == v_id).all()
    assert len(vehicles) >= 6
    for v in vehicles:
        assert not v.plate_no_hash.startswith("59C-")  # Raw plate must NOT exist
        assert len(v.plate_no_hash) == 64              # Must be 64-char SHA-256 hash!

    orders = db_session.query(LogisticsOrder).filter(LogisticsOrder.dataset_version_id == v_id).all()
    assert len(orders) >= 8
    for o in orders:
        assert o.customer_node_code.startswith("CUST_")  # Customer must be anonymized!

    # Query dataset registry endpoint
    list_resp = client.get("/api/v1/data/datasets")
    assert list_resp.status_code == 200
    datasets = list_resp.json()["data"]
    assert any(d["name"] == "Bộ Dữ Liệu Logistics Q7 Nghiệm Thu" for d in datasets)

    # Query dataset detail
    d_id = com_data["dataset_id"]
    detail_resp = client.get(f"/api/v1/data/datasets/{d_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["data"]["current_version_no"] >= 1


def test_datacenter_ui_endpoint(client):
    """Verify that GET /datacenter returns the interactive Web UI."""
    resp = client.get("/datacenter")
    assert resp.status_code == 200
    assert "html" in resp.headers["content-type"]
    assert "DATA CENTER" in resp.text
    assert "FEC 2.1" in resp.text
