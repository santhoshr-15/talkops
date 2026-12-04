"""Lightweight thread-safe pub/sub event bus for SSE UI telemetry."""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

_lock = threading.Lock()
_subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = []


def subscribe() -> asyncio.Queue[dict[str, Any]]:
    """Register an asyncio.Queue subscriber bound to the current event loop."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
    with _lock:
        _subscribers.append((loop, queue))
    return queue


def unsubscribe(queue: asyncio.Queue[dict[str, Any]]) -> None:
    """Remove a subscriber queue."""
    with _lock:
        _subscribers[:] = [(lp, q) for lp, q in _subscribers if q is not queue]


def emit_event(event_type: str, data: dict[str, Any]) -> None:
    """Broadcast an event to all active SSE subscribers from any thread."""
    payload = {"type": event_type, "ts": time.time(), "data": data}
    with _lock:
        targets = list(_subscribers)

    for loop, queue in targets:
        if loop.is_closed():
            continue

        def _put(q: asyncio.Queue[dict[str, Any]] = queue, item: dict[str, Any] = payload) -> None:
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(item)
            except asyncio.QueueFull:
                pass

        try:
            loop.call_soon_threadsafe(_put)
        except RuntimeError:
            pass
