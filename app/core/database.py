# -*- coding: utf-8 -*-
"""
Database Engine & Session Management.
Supports both SQLite (local demo) and PostgreSQL 16 + PostGIS (cloud staging).
"""

from typing import Generator
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from app.core.config import settings

# Create engine with appropriate parameters
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False,
    pool_pre_ping=True
)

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
