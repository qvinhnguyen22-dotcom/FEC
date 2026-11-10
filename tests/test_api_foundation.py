# -*- coding: utf-8 -*-
"""
API Foundation, RBAC, Validation & Unified Envelope Tests.
"""

import pytest
from app.schemas.common import PaginationParams, ProvenanceLabel


def test_root_endpoint(client):
    """Test GET / returns basic system status and links."""
    resp = client.get("/")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ONLINE"
    assert "version" in data
    assert "api_v1" in data


def test_health_endpoints(client):
    """Test both /health and /api/v1/health endpoints."""
    for path in ["/health", "/api/v1/health"]:
        resp = client.get(path)
        assert resp.status_code == 200
        body = resp.json()

        assert body["status"] == "success"
        assert body["provenance"] == "[OBSERVED]"
        assert "timestamp" in body
        data = body["data"]
        assert data["status"] == "HEALTHY"
        assert data["database"] == "CONNECTED"


def test_rbac_admin_allowed(client, auth_headers):
    """ROLE_ADMIN is allowed to access admin-only endpoint."""
    admin_hdr = auth_headers("admin", "Admin@2026")
    resp = client.get("/api/v1/auth/rbac-test/admin", headers=admin_hdr)
    assert resp.status_code == 200
    assert resp.json()["status"] == "success"


def test_rbac_dispatcher_forbidden_on_admin_endpoint(client, auth_headers):
    """ROLE_DISPATCHER is rejected with 403 on admin-only endpoint."""
    disp_hdr = auth_headers("dispatcher_q7", "Dispatcher@2026")
    resp = client.get("/api/v1/auth/rbac-test/admin", headers=disp_hdr)
    assert resp.status_code == 403
    body = resp.json()
    assert body["status"] == "ERROR"
    assert body["error"]["code"] == "FORBIDDEN"


def test_rbac_dispatcher_allowed_on_dispatcher_endpoint(client, auth_headers):
    """ROLE_DISPATCHER is allowed to access dispatcher endpoint."""
    disp_hdr = auth_headers("dispatcher_q7", "Dispatcher@2026")
    resp = client.get("/api/v1/auth/rbac-test/dispatcher", headers=disp_hdr)
    assert resp.status_code == 200
    assert resp.json()["status"] == "success"


def test_rbac_cfo_forbidden_on_dispatcher_endpoint(client, auth_headers):
    """ROLE_CFO is rejected on dispatcher endpoint."""
    cfo_hdr = auth_headers("cfo_lead", "Cfo@2026")
    resp = client.get("/api/v1/auth/rbac-test/dispatcher", headers=cfo_hdr)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_payload_validation_error_format(client):
    """Submitting invalid schema payload returns structured 422 error envelope."""
    resp = client.post("/api/v1/auth/login", json={"invalid_field": 123})
    assert resp.status_code == 422
    body = resp.json()

    assert body["status"] == "ERROR"
    assert body["error"]["code"] == "REQUEST_VALIDATION_ERROR"
    assert "validation_errors" in body["error"]["details"]
    assert len(body["error"]["details"]["validation_errors"]) > 0


def test_pagination_params_validation():
    """Verify PaginationParams boundary rules."""
    params = PaginationParams(page=2, page_size=50)
    assert params.page == 2
    assert params.page_size == 50
    assert params.offset == 50

    # Default values
    default_params = PaginationParams()
    assert default_params.page == 1
    assert default_params.page_size == 20
    assert default_params.offset == 0
