"""
Async Event Bus — singleton pub/sub hub for the realtime layer.

Design:
  - asyncio.Queue per subscriber (channel_id + event_type pattern)
  - Event throttling: max 1 event per (channel_id, event_type) per throttle_seconds
  - Replay protection: deduplication within a 60-second window
  - No DB access — purely in-memory routing
  - Thread-safe via asyncio primitives only (not designed for multi-process)
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

# Throttle: same (channel_id, event_type) won't re-fire within this window
_DEFAULT_THROTTLE_SECONDS = 30

# Replay dedup window in seconds
_DEDUP_WINDOW_SECONDS = 60

# Max queue depth per subscriber before old events are dropped
_MAX_QUEUE_DEPTH = 100


@dataclass
class BusEvent:
    event_id: str
    channel_id: str
    platform: str
    event_type: str
    source: str
    payload: Dict[str, Any] = field(default_factory=dict)
    emitted_at: float = field(default_factory=time.monotonic)


class EventBus:
    """Singleton async event bus."""

    def __init__(self) -> None:
        # subscriber_id → (pattern_fn, asyncio.Queue)
        self._subscribers: Dict[str, tuple[Callable[[BusEvent], bool], asyncio.Queue]] = {}

        # (channel_id, event_type) → last emit monotonic time
        self._throttle_state: Dict[tuple, float] = {}

        # event_ids seen in last _DEDUP_WINDOW_SECONDS
        self._seen_ids: Dict[str, float] = {}

        self._lock = asyncio.Lock()

    # ── Publish ───────────────────────────────────────────────────────────────

    async def publish(
        self,
        channel_id: str,
        platform: str,
        event_type: str,
        source: str,
        payload: Dict[str, Any] | None = None,
        throttle_seconds: int = _DEFAULT_THROTTLE_SECONDS,
        event_id: str | None = None,
    ) -> Optional[BusEvent]:
        """
        Emit an event. Returns the BusEvent if dispatched, None if throttled/deduped.
        """
        eid = event_id or str(uuid.uuid4())
        now = time.monotonic()

        async with self._lock:
            # Replay dedup
            self._prune_seen(now)
            if eid in self._seen_ids:
                logger.debug("[EventBus] dedup suppressed event_id=%s", eid)
                return None
            self._seen_ids[eid] = now

            # Throttle check
            throttle_key = (channel_id, event_type)
            last_emit = self._throttle_state.get(throttle_key, 0.0)
            if throttle_seconds > 0 and (now - last_emit) < throttle_seconds:
                logger.debug(
                    "[EventBus] throttled channel=%s type=%s (%.0fs remaining)",
                    channel_id, event_type, throttle_seconds - (now - last_emit),
                )
                return None

            self._throttle_state[throttle_key] = now

        event = BusEvent(
            event_id=eid,
            channel_id=channel_id,
            platform=platform,
            event_type=event_type,
            source=source,
            payload=payload or {},
            emitted_at=now,
        )

        # Dispatch to matching subscribers
        dispatched = 0
        for sub_id, (pattern_fn, queue) in list(self._subscribers.items()):
            if pattern_fn(event):
                if queue.qsize() >= _MAX_QUEUE_DEPTH:
                    try:
                        queue.get_nowait()  # drop oldest
                    except asyncio.QueueEmpty:
                        pass
                await queue.put(event)
                dispatched += 1

        logger.debug(
            "[EventBus] published channel=%s type=%s dispatched_to=%d",
            channel_id, event_type, dispatched,
        )
        return event

    # ── Subscribe ─────────────────────────────────────────────────────────────

    def subscribe(
        self,
        pattern_fn: Callable[[BusEvent], bool],
        maxsize: int = _MAX_QUEUE_DEPTH,
    ) -> tuple[str, asyncio.Queue]:
        """
        Register a subscriber. Returns (subscriber_id, queue).
        Caller reads from the queue; call unsubscribe(subscriber_id) when done.
        """
        sub_id = str(uuid.uuid4())
        queue: asyncio.Queue = asyncio.Queue(maxsize=maxsize)
        self._subscribers[sub_id] = (pattern_fn, queue)
        logger.debug("[EventBus] subscriber registered sub_id=%s", sub_id)
        return sub_id, queue

    def unsubscribe(self, subscriber_id: str) -> None:
        self._subscribers.pop(subscriber_id, None)
        logger.debug("[EventBus] subscriber removed sub_id=%s", subscriber_id)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _prune_seen(self, now: float) -> None:
        cutoff = now - _DEDUP_WINDOW_SECONDS
        self._seen_ids = {
            eid: ts for eid, ts in self._seen_ids.items() if ts >= cutoff
        }

    def reset_throttle(self, channel_id: str, event_type: str) -> None:
        """Force-clear throttle for a specific channel+type (testing / manual override)."""
        self._throttle_state.pop((channel_id, event_type), None)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)


# Module-level singleton
_bus: Optional[EventBus] = None


def get_bus() -> EventBus:
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus
