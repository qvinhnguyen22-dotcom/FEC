# -*- coding: utf-8 -*-
"""
Authentication & JWT Security Unit & Integration Tests.
"""

import pytest
from app.core.security import hash_password, verify_password, create_access_token, decode_access_token


def test_password_hashing_and_verification():
    """Verify bcrypt salt hashing and comparison logic."""
    raw_pw = "SecurePass@2026"
    hashed = hash_password(raw_pw)

    assert hashed != raw_pw
    assert verify_password(raw_pw, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_jwt_token_generation_and_decode():
    """Verify JWT payload signing, serializing, and decoding."""
    payload = {"sub": "user-uuid-1234", "username": "test_user", "role": "ROLE_DISPATCHER"}
    token = create_access_token(payload)

    assert isinstance(token, str)
    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == "user-uuid-1234"
    assert decoded["username"] == "test_user"
    assert decoded["role"] == "ROLE_DISPATCHER"
    assert "exp" in decoded


def test_login_success(client):
    """Test POST /api/v1/auth/login with valid admin credentials."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "Admin@2026"}
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["status"] == "success"
    assert data["provenance"] == "[OBSERVED]"
    token_data = data["data"]
    assert "access_token" in token_data
    assert token_data["token_type"] == "bearer"
    assert token_data["user"]["username"] == "admin"
    assert token_data["user"]["role"] == "ROLE_ADMIN"


def test_login_invalid_password(client):
    """Test POST /api/v1/auth/login with wrong password returns 401."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "IncorrectPassword"}
    )
    assert resp.status_code == 401
    body = resp.json()
    assert body["status"] == "ERROR"
    assert body["error"]["code"] == "UNAUTHORIZED"


def test_login_unknown_user(client):
    """Test POST /api/v1/auth/login with non-existent user returns 401."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": "non_existent_ghost", "password": "AnyPassword"}
    )
    assert resp.status_code == 401
    body = resp.json()
    assert body["status"] == "ERROR"
    assert body["error"]["code"] == "UNAUTHORIZED"


def test_get_current_user_profile(client, auth_headers):
    """Test GET /api/v1/auth/me with valid Bearer token."""
    headers = auth_headers("dispatcher_q7", "Dispatcher@2026")
    resp = client.get("/api/v1/auth/me", headers=headers)

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    assert body["data"]["username"] == "dispatcher_q7"
    assert body["data"]["role"] == "ROLE_DISPATCHER"


def test_get_current_user_without_token(client):
    """Test GET /api/v1/auth/me without token returns 401."""
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    body = resp.json()
    assert body["status"] == "ERROR"
    assert body["error"]["code"] == "UNAUTHORIZED"


def test_get_current_user_with_invalid_token(client):
    """Test GET /api/v1/auth/me with junk token returns 401."""
    resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid_garbage_token"})
    assert resp.status_code == 401
    body = resp.json()
    assert body["status"] == "ERROR"
    assert body["error"]["code"] == "UNAUTHORIZED"
