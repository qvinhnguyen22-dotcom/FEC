# -*- coding: utf-8 -*-
"""
Health Check and System Status Endpoints.
Verifies system vitality, database connectivity, and environment metadata.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.core.database import get_db
from app.core.config import settings
from app.schemas.common import UnifiedResponse, ProvenanceLabel

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=UnifiedResponse[dict])
def health_check(db: Session = Depends(get_db)):
    """Comprehensive health check checking DB connectivity and runtime state."""
    db_status = "CONNECTED"
    try:
        db.execute(text("SELECT 1"))
    except Exception as e:
        db_status = f"ERROR: {str(e)}"

    is_healthy = db_status == "CONNECTED"

    data = {
        "system": settings.PROJECT_NAME,
        "version": settings.PROJECT_VERSION,
        "status": "HEALTHY" if is_healthy else "UNHEALTHY",
        "database": db_status,
        "environment": settings.ENVIRONMENT,
        "api_v1_prefix": settings.API_V1_STR,
    }

    return UnifiedResponse(
        status="success" if is_healthy else "error",
        data=data,
        provenance=ProvenanceLabel.OBSERVED
    )
