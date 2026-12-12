# -*- coding: utf-8 -*-
"""
Pytest Test Fixtures and TestClient Setup.
Configures isolated test SQLite database session and FastAPI dependency overrides.
"""

import pytest
from typing import Generator
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from app.core.database import Base, get_db
from app.main import app
from app.db.seed import seed_demo_data

TEST_DB_URL = "sqlite:///C:/FEC_PROJECT/test_fec.db"
test_engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Create all tables and seed base users once for test session."""
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    with TestingSessionLocal() as db:
        seed_demo_data(db)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Provide a transactional database session for unit tests."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)
    try:
        yield session
    finally:
        session.close()
        try:
            if transaction.is_active:
                transaction.rollback()
        except Exception:
            pass
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide TestClient with get_db dependency overridden to test db."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client: TestClient):
    """Helper fixture to generate Authorization headers for any registered user."""
    def _get_headers(username: str = "admin", password: str = "Admin@2026") -> dict:
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password}
        )
        assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
        token = resp.json()["data"]["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _get_headers


@pytest.fixture
def admin_token(auth_headers):
    return auth_headers("admin", "Admin@2026")["Authorization"].replace("Bearer ", "")


@pytest.fixture
def dispatcher_token(auth_headers):
    return auth_headers("dispatcher_q7", "Dispatcher@2026")["Authorization"].replace("Bearer ", "")


@pytest.fixture
def cfo_token(auth_headers):
    return auth_headers("cfo_lead", "Cfo@2026")["Authorization"].replace("Bearer ", "")


@pytest.fixture
def auth_client(client: TestClient, auth_headers) -> TestClient:
    """TestClient pre-authenticated with a valid Admin Bearer JWT for authorized workflow tests."""
    hdrs = auth_headers("admin", "Admin@2026")
    client.headers.update(hdrs)
    return client
