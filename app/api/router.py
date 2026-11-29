# -*- coding: utf-8 -*-
"""API Router aggregating v1 endpoints."""

from fastapi import APIRouter
from app.api.v1.health import router as health_router
from app.api.v1.auth import router as auth_router
from app.api.v1.data_center import router as data_center_router
from app.api.v1.flood import router as flood_router
from app.api.v1.fleet import router as fleet_router
from app.api.v1.orders import router as orders_router
from app.api.v1.economics import router as economics_router
from app.api.v1.optimization import router as optimization_router
from app.api.v1.ai import router as ai_router
from app.api.v1.scenarios import router as scenarios_router
from app.api.v1.governance import router as governance_router
from app.api.v1.reports import router as reports_router
from app.api.v1.sos import router as sos_router
from app.api.v1.enterprise import router as enterprise_router
from app.api.v1.marketplace import router as marketplace_router
from app.api.v1.events import router as events_router
from app.api.v1.rescue_resources import router as rescue_resources_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(data_center_router)
api_v1_router.include_router(flood_router)
api_v1_router.include_router(fleet_router)
api_v1_router.include_router(orders_router)
api_v1_router.include_router(economics_router)
api_v1_router.include_router(optimization_router)
api_v1_router.include_router(ai_router)
api_v1_router.include_router(scenarios_router)
api_v1_router.include_router(governance_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(sos_router)
api_v1_router.include_router(enterprise_router)
api_v1_router.include_router(marketplace_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(rescue_resources_router)
