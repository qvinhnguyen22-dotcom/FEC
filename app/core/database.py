# -*- coding: utf-8 -*-
"""
Database Engine & Session Management.
Supports both SQLite (local demo) and PostgreSQL 16 + PostGIS (cloud staging).
"""

from typing import Generator
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from app.core.config import settings

# Create engine with appropriate parameters
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False
    connect_args["timeout"] = 15

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False,
    pool_pre_ping=True
)

if settings.DATABASE_URL.startswith("sqlite") and ":memory:" not in settings.DATABASE_URL:
    @event.listens_for(engine, "connect")
    def _set_sqlite_wal_pragma(dbapi_connection, connection_record):
        try:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA busy_timeout=5000;")
            cursor.close()
        except Exception:
            pass

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def ensure_schema_migrations(target_engine=None) -> None:
    """Idempotently add backward-compatible columns and new tables to existing SQLite/SQL databases."""
    eng = target_engine or engine
    try:
        import app.models.schema  # noqa: F401 - ensure all ORM models are registered on Base
        Base.metadata.create_all(bind=eng)
        insp = inspect(eng)
        existing_tables = set(insp.get_table_names())
        migrations = [
            ("road_segments", "dataset_version_id", "ALTER TABLE road_segments ADD COLUMN dataset_version_id VARCHAR(36)"),
            ("road_segments", "road_name", "ALTER TABLE road_segments ADD COLUMN road_name VARCHAR(128)"),
            ("road_segments", "highway_type", "ALTER TABLE road_segments ADD COLUMN highway_type VARCHAR(32)"),
            ("road_segments", "oneway", "ALTER TABLE road_segments ADD COLUMN oneway BOOLEAN NOT NULL DEFAULT 0"),
            ("road_segments", "source", "ALTER TABLE road_segments ADD COLUMN source VARCHAR(32) NOT NULL DEFAULT 'MANUAL'"),
            ("dispatch_plans", "route_geometry_json", "ALTER TABLE dispatch_plans ADD COLUMN route_geometry_json TEXT"),
            ("emergency_stations", "dataset_version_id", "ALTER TABLE emergency_stations ADD COLUMN dataset_version_id VARCHAR(36)"),
            ("scenarios", "peak_flood_hour", "ALTER TABLE scenarios ADD COLUMN peak_flood_hour FLOAT NOT NULL DEFAULT 17.0"),
            # FEC 3.0 Multi-Tenant Enterprise & Rescue Marketplace columns
            ("import_batches", "tenant_id", "ALTER TABLE import_batches ADD COLUMN tenant_id VARCHAR(36)"),
            ("facilities", "tenant_id", "ALTER TABLE facilities ADD COLUMN tenant_id VARCHAR(36)"),
            ("fleet_vehicles", "tenant_id", "ALTER TABLE fleet_vehicles ADD COLUMN tenant_id VARCHAR(36)"),
            ("logistics_orders", "tenant_id", "ALTER TABLE logistics_orders ADD COLUMN tenant_id VARCHAR(36)"),
            ("emergency_stations", "partner_tenant_id", "ALTER TABLE emergency_stations ADD COLUMN partner_tenant_id VARCHAR(36)"),
            ("emergency_stations", "station_kind", "ALTER TABLE emergency_stations ADD COLUMN station_kind VARCHAR(24) NOT NULL DEFAULT 'PUBLIC_PARTNER'"),
            ("sos_incidents", "requester_tier", "ALTER TABLE sos_incidents ADD COLUMN requester_tier VARCHAR(24) NOT NULL DEFAULT 'FREE'"),
            ("sos_incidents", "tenant_id", "ALTER TABLE sos_incidents ADD COLUMN tenant_id VARCHAR(36)"),
            ("sos_incidents", "vehicle_subtype", "ALTER TABLE sos_incidents ADD COLUMN vehicle_subtype VARCHAR(24) NOT NULL DEFAULT 'CAR_OR_TRUCK'"),
            ("sos_incidents", "gross_reference_fare_vnd", "ALTER TABLE sos_incidents ADD COLUMN gross_reference_fare_vnd INTEGER NOT NULL DEFAULT 0"),
            ("sos_incidents", "tier_discount_vnd", "ALTER TABLE sos_incidents ADD COLUMN tier_discount_vnd INTEGER NOT NULL DEFAULT 0"),
            ("sos_incidents", "final_user_price_vnd", "ALTER TABLE sos_incidents ADD COLUMN final_user_price_vnd INTEGER NOT NULL DEFAULT 0"),
            ("sos_incidents", "platform_take_rate_pct", "ALTER TABLE sos_incidents ADD COLUMN platform_take_rate_pct FLOAT NOT NULL DEFAULT 0.0"),
            ("sos_incidents", "platform_commission_vnd", "ALTER TABLE sos_incidents ADD COLUMN platform_commission_vnd INTEGER NOT NULL DEFAULT 0"),
            ("sos_incidents", "rescuer_payout_vnd", "ALTER TABLE sos_incidents ADD COLUMN rescuer_payout_vnd INTEGER NOT NULL DEFAULT 0"),
            ("sos_incidents", "csr_subsidy_vnd", "ALTER TABLE sos_incidents ADD COLUMN csr_subsidy_vnd INTEGER NOT NULL DEFAULT 0"),
            ("sos_incidents", "pricing_regime", "ALTER TABLE sos_incidents ADD COLUMN pricing_regime VARCHAR(32) NOT NULL DEFAULT 'HUMANITARIAN_ZERO_FEE'"),
            ("users", "tenant_id", "ALTER TABLE users ADD COLUMN tenant_id VARCHAR(36)"),
            ("users", "station_name", "ALTER TABLE users ADD COLUMN station_name VARCHAR(128)"),
            ("enterprise_tenants", "conversation_status", "ALTER TABLE enterprise_tenants ADD COLUMN conversation_status VARCHAR(24) NOT NULL DEFAULT 'OPEN'"),
            ("platform_messages", "is_read_by_command", "ALTER TABLE platform_messages ADD COLUMN is_read_by_command BOOLEAN NOT NULL DEFAULT 0"),
            ("enterprise_exceptions", "billing_mode", "ALTER TABLE enterprise_exceptions ADD COLUMN billing_mode VARCHAR(32) NOT NULL DEFAULT 'INCLUDED_SLA'"),
            ("enterprise_exceptions", "exception_fee_vnd", "ALTER TABLE enterprise_exceptions ADD COLUMN exception_fee_vnd INTEGER NOT NULL DEFAULT 0"),
            ("enterprise_exceptions", "sla_target_minutes", "ALTER TABLE enterprise_exceptions ADD COLUMN sla_target_minutes INTEGER NOT NULL DEFAULT 15"),
            ("enterprise_exceptions", "ai_proposal_json", "ALTER TABLE enterprise_exceptions ADD COLUMN ai_proposal_json TEXT"),
            ("enterprise_exceptions", "ai_analysis_summary", "ALTER TABLE enterprise_exceptions ADD COLUMN ai_analysis_summary TEXT"),
            ("scenarios", "command_directive_json", "ALTER TABLE scenarios ADD COLUMN command_directive_json TEXT"),
        ]
        with eng.begin() as conn:
            for tbl, col, ddl in migrations:
                if tbl not in existing_tables:
                    continue
                cols = {c["name"] for c in insp.get_columns(tbl)}
                if col not in cols:
                    conn.execute(text(ddl))
    except Exception:
        pass


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that provides a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
