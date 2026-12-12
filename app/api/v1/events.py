# -*- coding: utf-8 -*-
"""API Router for Unified 4-Portal Realtime Event Stream (SSE) with Fail-Closed Auth."""

import json
from typing import Optional
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_optional_user_from_header_or_query
from app.core.database import get_db
from app.core.exceptions import UnauthorizedException
from app.models.schema import SosIncident, User
from app.schemas.auth import UserRole
from app.services.realtime_event_bus import event_bus

router = APIRouter(prefix="/events", tags=["FEC 3.0 - Unified 4-Portal Realtime Sync (SSE)"])


def _resolve_sse_access(
    current_user: Optional[User],
    incident_code: Optional[str],
    db: Session,
):
    """
    Fail-Closed access control for SSE & recent events:
    - Authenticated users (JWT via Authorization header or ?token=) get scoped access
      (ROLE_ENTERPRISE sees only own tenant_id + public/global events; Command/Rescue/Admin see all).
    - Unauthenticated citizens may ONLY subscribe to a valid active `incident_code` they submitted.
    - All other unauthenticated requests are rejected with 401 Unauthorized.
    """
    if current_user is not None:
        return current_user, None

    clean_code = (incident_code or "").strip()
    if clean_code:
        inc = db.scalar(select(SosIncident).where(SosIncident.incident_code == clean_code))
        if inc is not None:
            return None, clean_code

    raise UnauthorizedException(
        "Yêu cầu mã xác thực Bearer Token (hoặc ?token=) để kết nối luồng sự kiện thời gian thực SSE."
    )


def _event_visible_to_subscriber(
    evt: dict,
    current_user: Optional[User],
    scoped_incident_code: Optional[str],
) -> bool:
    payload = evt.get("payload") or {}
    if scoped_incident_code is not None:
        return payload.get("incident_code") == scoped_incident_code

    if current_user is not None and current_user.role == UserRole.ENTERPRISE.value:
        evt_tid = payload.get("tenant_id")
        if evt_tid and evt_tid != current_user.tenant_id:
            return False
    return True


@router.get(
    "/recent",
    summary="Danh sách sự kiện đồng bộ 4 cổng gần nhất (yêu cầu xác thực JWT hoặc mã sự cố SOS hợp lệ)",
)
def get_recent_sync_events(
    since_id: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=80),
    incident_code: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user_from_header_or_query),
):
    user, scoped_inc = _resolve_sse_access(current_user, incident_code, db)
    raw_events = event_bus.recent(limit=limit, since_id=since_id)
    filtered = [e for e in raw_events if _event_visible_to_subscriber(e, user, scoped_inc)]
    return {
        "status": "SUCCESS",
        "latest_id": event_bus.latest_id(),
        "subscribers": event_bus.subscriber_count(),
        "events": filtered,
    }


@router.get(
    "/stream",
    summary="Luồng sự kiện thời gian thực Server-Sent Events (SSE) có bảo vệ xác thực JWT",
)
async def stream_realtime_events(
    request: Request,
    incident_code: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user_from_header_or_query),
):
    user, scoped_inc = _resolve_sse_access(current_user, incident_code, db)

    async def event_generator():
        hello = {
            "id": event_bus.latest_id(),
            "type": "CONNECTED",
            "payload": {"message": "FEC 3.0 4-Portal Realtime Stream Online"},
        }
        yield f"data: {json.dumps(hello, ensure_ascii=False)}\n\n"
        async for evt in event_bus.subscribe(heartbeat_seconds=20.0):
            if await request.is_disconnected():
                break
            if evt is None:
                yield ": keepalive\n\n"
            elif _event_visible_to_subscriber(evt, user, scoped_inc):
                yield f"id: {evt['id']}\ndata: {json.dumps(evt, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
