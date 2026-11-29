# -*- coding: utf-8 -*-
"""
Unified 4-Portal Realtime Event Bus (FEC 3.0).

Thread-safe in-memory Pub/Sub broker powering Server-Sent Events (SSE) across:
  1. /dashboard  (Central Command Center)
  2. /enterprise (Enterprise & Factory Portal)
  3. /rescue     (Rescue Partner & Fleet Portal)
  4. /sos        (Citizen Mobile SOS App)

Zero external dependencies (no Redis needed); works across laptops & mobile phones on LAN.
"""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
import threading
from typing import Any, AsyncIterator, Deque, Dict, List, Optional, Tuple


class RealtimeEventBus:
    """Thread-safe & asyncio-safe event broker for cross-portal SSE synchronization."""

    def __init__(self, history_size: int = 80) -> None:
        self._lock = threading.Lock()
        self._seq: int = 0
        self._history: Deque[Dict[str, Any]] = deque(maxlen=history_size)
        self._subscribers: List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []

    def publish(self, event_type: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Publish an event from either a sync worker thread or an async coroutine."""
        clean_type = str(event_type or "SYNC_PING").strip().upper()
        with self._lock:
            self._seq += 1
            evt: Dict[str, Any] = {
                "id": self._seq,
                "type": clean_type,
                "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "payload": payload or {},
            }
            self._history.append(evt)
            targets = list(self._subscribers)

        for loop, queue in targets:
            try:
                if loop.is_closed():
                    continue
                loop.call_soon_threadsafe(self._safe_put, queue, evt)
            except Exception:
                pass
        return evt

    @staticmethod
    def _safe_put(queue: asyncio.Queue, evt: Dict[str, Any]) -> None:
        try:
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            queue.put_nowait(evt)
        except Exception:
            pass

    def recent(self, limit: int = 25, since_id: int = 0) -> List[Dict[str, Any]]:
        """Return recent events (optionally filtered by event id > since_id)."""
        with self._lock:
            items = [e for e in self._history if e["id"] > since_id]
        if limit > 0:
            items = items[-limit:]
        return items

    def latest_id(self) -> int:
        with self._lock:
            return self._seq

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    async def subscribe(self, heartbeat_seconds: float = 20.0) -> AsyncIterator[Optional[Dict[str, Any]]]:
        """Async generator yielding live events (or None on keepalive timeout)."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        entry = (loop, queue)
        with self._lock:
            self._subscribers.append(entry)
        try:
            while True:
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=heartbeat_seconds)
                    yield evt
                except asyncio.TimeoutError:
                    yield None
        finally:
            with self._lock:
                try:
                    self._subscribers.remove(entry)
                except ValueError:
                    pass


# Global singleton broker shared across all FastAPI routers & services
event_bus = RealtimeEventBus()
