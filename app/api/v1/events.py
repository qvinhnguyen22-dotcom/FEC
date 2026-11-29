# -*- coding: utf-8 -*-
"""API Router for Unified 4-Portal Realtime Event Stream (SSE)."""

import json
from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse

from app.services.realtime_event_bus import event_bus

router = APIRouter(prefix="/events", tags=["FEC 3.0 - Unified 4-Portal Realtime Sync (SSE)"])


@router.get(
    "/recent",
    summary="Danh sách sự kiện đồng bộ 4 cổng gần nhất (dùng cho catch-up và kiểm tra realtime)",
)
def get_recent_sync_events(
    since_id: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=80),
):
    return {
        "status": "SUCCESS",
        "latest_id": event_bus.latest_id(),
        "subscribers": event_bus.subscriber_count(),
        "events": event_bus.recent(limit=limit, since_id=since_id),
    }


@router.get(
    "/stream",
    summary="Luồng sự kiện thời gian thực Server-Sent Events (SSE) xuyên thiết bị cho /dashboard, /enterprise, /rescue, /sos",
)
async def stream_realtime_events(request: Request):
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
            else:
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
