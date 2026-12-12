# -*- coding: utf-8 -*-
"""
Main FastAPI Application Entrypoint for FLOOD ECONOMIC COMMANDER (FEC).
Configures middleware, exception handlers, API routers, and health probes.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
import os
from fastapi.exceptions import RequestValidationError
from app.core.config import settings
from app.core.logging import setup_logging, logger
from app.core.exceptions import (
    FECBaseException,
    fec_exception_handler,
    validation_exception_handler,
    generic_exception_handler
)
from app.api.router import api_v1_router
from app.api.v1.health import health_check
from app.core.database import get_db, ensure_schema_migrations
from fastapi import Depends
from sqlalchemy.orm import Session


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager for startup and shutdown procedures."""
    setup_logging()
    ensure_schema_migrations()
    try:
        from app.core.database import SessionLocal
        from app.db.cluster_bootstrap import bootstrap_5clusters_if_needed
        from app.services.business.enterprise_portal_service import EnterprisePortalService
        with SessionLocal() as startup_db:
            bootstrap_5clusters_if_needed(startup_db)
            EnterprisePortalService(startup_db).ensure_ecosystem_seeded()
    except Exception as exc:
        logger.warning(f"Startup ecosystem reconciliation skipped: {exc}")
    logger.info(f"Starting {settings.PROJECT_NAME} v{settings.PROJECT_VERSION} in {settings.ENVIRONMENT} mode...")
    yield
    logger.info(f"Shutting down {settings.PROJECT_NAME}...")


def create_application() -> FastAPI:
    """FastAPI application factory."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.PROJECT_VERSION,
        description="Hệ thống hỗ trợ ra quyết định thông minh kết hợp dữ liệu ngập lụt, kinh tế và logistics.",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json"
    )

    # Configure CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register Exception Handlers
    app.add_exception_handler(FECBaseException, fec_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # Root Health Check (Supports root-level probes)
    @app.get("/health", tags=["Health"], include_in_schema=False)
    def root_health(db: Session = Depends(get_db)):
        return health_check(db)

    @app.get("/datacenter", response_class=HTMLResponse, tags=["Frontend"])
    def datacenter_ui():
        """Serve the interactive Data Center Web Wizard."""
        template_path = os.path.join(settings.PROJECT_ROOT, "app", "templates", "datacenter.html")
        if not os.path.exists(template_path):
            return HTMLResponse("<h1>Data Center UI not found</h1>", status_code=404)
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
        return HTMLResponse(content=content)

    @app.get("/flood-map", response_class=HTMLResponse, tags=["Frontend"])
    def flood_map_ui():
        """Serve the interactive Real-time Flood Intelligence GIS Map."""
        template_path = os.path.join(settings.PROJECT_ROOT, "app", "templates", "flood_map.html")
        if not os.path.exists(template_path):
            return HTMLResponse("<h1>Flood Map UI not found</h1>", status_code=404)
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
        return HTMLResponse(content=content)

    @app.get("/dashboard", response_class=HTMLResponse, tags=["Frontend"])
    def dashboard_ui():
        """Serve the unified Executive Command Dashboard."""
        template_path = os.path.join(settings.PROJECT_ROOT, "app", "templates", "dashboard.html")
        if not os.path.exists(template_path):
            return HTMLResponse("<h1>Dashboard UI not found</h1>", status_code=404)
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
        return HTMLResponse(content=content)

    @app.get("/sos", response_class=HTMLResponse, tags=["Frontend"])
    def sos_mobile_ui():
        """Serve the Mobile Citizen & Driver SOS Emergency Portal (F08)."""
        template_path = os.path.join(settings.PROJECT_ROOT, "app", "templates", "sos_mobile.html")
        if not os.path.exists(template_path):
            return HTMLResponse("<h1>SOS Mobile Portal not found</h1>", status_code=404)
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
        return HTMLResponse(content=content)

    @app.get("/rescue", response_class=HTMLResponse, tags=["Frontend"])
    def rescue_partner_ui():
        """Serve the Dedicated Rescue Center & Partner Dispatch Portal (Grab Driver-Style UI)."""
        template_path = os.path.join(settings.PROJECT_ROOT, "app", "templates", "rescue_partner.html")
        if not os.path.exists(template_path):
            return HTMLResponse("<h1>Rescue Partner Portal not found</h1>", status_code=404)
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
        return HTMLResponse(content=content)

    @app.get("/enterprise", response_class=HTMLResponse, tags=["Frontend"])
    def enterprise_portal_ui():
        """Serve the Unified Enterprise Logistics & Manufacturing Factory SaaS Portal (FEC 3.0)."""
        template_path = os.path.join(settings.PROJECT_ROOT, "app", "templates", "enterprise.html")
        if not os.path.exists(template_path):
            return HTMLResponse("<h1>Enterprise Portal UI not found</h1>", status_code=404)
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
        return HTMLResponse(content=content)

    @app.get("/", tags=["Root"])
    def root():
        return {
            "system": settings.PROJECT_NAME,
            "version": settings.PROJECT_VERSION,
            "status": "ONLINE",
            "docs": "/docs",
            "dashboard_ui": "/dashboard",
            "enterprise_ui": "/enterprise",
            "sos_mobile_ui": "/sos",
            "rescue_partner_ui": "/rescue",
            "datacenter_ui": "/datacenter",
            "flood_map_ui": "/flood-map",
            "api_v1": settings.API_V1_STR
        }

    # Include API Routers
    app.include_router(api_v1_router, prefix=settings.API_V1_STR)

    # Mount Static Assets only (NEVER expose raw UPLOAD_DIR containing sensitive enterprise Excel files)
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import FileResponse
    from fastapi import HTTPException
    static_dir = os.path.join(os.path.dirname(__file__), "static")
    if os.path.exists(static_dir):
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

    sos_upload_dir = os.path.realpath(os.path.join(settings.UPLOAD_DIR, "sos"))
    os.makedirs(sos_upload_dir, exist_ok=True)
    allowed_sos_image_exts = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

    @app.get("/uploads/sos/{filename}", include_in_schema=False)
    def serve_sos_incident_photo(filename: str):
        """Serve ONLY validated SOS scene photos (blocks path traversal and enterprise Excel uploads)."""
        safe_name = os.path.basename(filename)
        if not safe_name or safe_name != filename or ".." in filename:
            raise HTTPException(status_code=404, detail="Không tìm thấy tệp ảnh sự cố.")
        _, ext = os.path.splitext(safe_name.lower())
        if ext not in allowed_sos_image_exts:
            raise HTTPException(status_code=404, detail="Định dạng tệp không được phép truy cập công khai.")
        full_path = os.path.realpath(os.path.join(sos_upload_dir, safe_name))
        if not full_path.startswith(sos_upload_dir + os.sep) or not os.path.isfile(full_path):
            raise HTTPException(status_code=404, detail="Không tìm thấy tệp ảnh sự cố.")
        return FileResponse(full_path, headers={"X-Content-Type-Options": "nosniff"})

    return app


app = create_application()
