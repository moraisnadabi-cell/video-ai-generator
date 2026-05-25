"""
Infrastructure Event Stream — centralized event publish/subscribe layer.

Provides a low-latency in-memory event bus with backpressure protection,
event durability abstraction, and a Redis-compatible interface contract.

Design:
  - Stateful singleton: EventStreamEngine (module-level instance)
  - Thread-safe: asyncio.Lock for all mutations
  - Backpressure: ring-buffer drops oldest events when buffer is full
  - Durability abstraction: flush_to_backend() is a no-op here, Redis-ready
  - Replay-safe: all events are timestamped and sequenced
  - Explainable: every published event carries source, severity, and payload

Part 12 readiness: swap _backend to RedisBackend without changing callers.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants (Part 11) ────────────────────────────────────────────────
_RING_BUFFER_SIZE   = 500    # max events retained in memory
_MAX_SUBSCRIBERS    = 50     # per event type
_BACKPRESSURE_WARN  = 400    # warn when buffer exceeds this
_SEVERITY_RANK      = {"critical": 4, "error": 3, "warning": 2, "info": 1}


@dataclass
class InfraEvent:
    event_id:   str
    event_type: str
    source:     str
    severity:   str         # info | warning | error | critical
    payload:    Dict[str, Any]
    sequence:   int
    ts:         float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id":   self.event_id,
            "event_type": self.event_type,
            "source":     self.source,
            "severity":   self.severity,
            "payload":    self.payload,
            "sequence":   self.sequence,
            "ts":         self.ts,
        }


class EventStreamEngine:
    """
    In-memory event bus with ring-buffer durability abstraction.

    Publish-subscribe with optional per-type callbacks.
    Redis/broker integration: replace _buffer with a streaming backend.
    """

    def __init__(self) -> None:
        self._buffer:      deque[InfraEvent] = deque(maxlen=_RING_BUFFER_SIZE)
        self._subscribers: Dict[str, List[Callable]] = {}
        self._lock         = asyncio.Lock()
        self._sequence     = 0
        self._published    = 0
        self._dropped      = 0

    def _next_seq(self) -> int:
        self._sequence += 1
        return self._sequence

    async def publish(
        self,
        event_type: str,
        source: str,
        payload: Optional[Dict[str, Any]] = None,
        severity: str = "info",
    ) -> InfraEvent:
        async with self._lock:
            if len(self._buffer) >= _BACKPRESSURE_WARN:
                logger.warning("[EventStream] Buffer high-watermark reached (%d/%d)",
                               len(self._buffer), _RING_BUFFER_SIZE)

            event = InfraEvent(
                event_id=str(uuid.uuid4())[:8],
                event_type=event_type,
                source=source,
                severity=severity,
                payload=payload or {},
                sequence=self._next_seq(),
            )
            self._buffer.append(event)
            self._published += 1

            # Fire registered callbacks for this event type
            for cb in self._subscribers.get(event_type, []):
                try:
                    if asyncio.iscoroutinefunction(cb):
                        asyncio.create_task(cb(event))
                    else:
                        cb(event)
                except Exception as e:
                    logger.warning("[EventStream] Subscriber callback error: %s", e)

            logger.debug("[EventStream] published event_type=%s seq=%d", event_type, event.sequence)
            return event

    def subscribe(self, event_type: str, callback: Callable) -> bool:
        subs = self._subscribers.setdefault(event_type, [])
        if len(subs) >= _MAX_SUBSCRIBERS:
            logger.warning("[EventStream] Max subscribers reached for %s", event_type)
            return False
        subs.append(callback)
        return True

    def unsubscribe(self, event_type: str, callback: Callable) -> bool:
        subs = self._subscribers.get(event_type, [])
        if callback in subs:
            subs.remove(callback)
            return True
        return False

    def recent(self, limit: int = 50, event_type: Optional[str] = None) -> List[InfraEvent]:
        events = list(self._buffer)
        if event_type:
            events = [e for e in events if e.event_type == event_type]
        return events[-limit:]

    def stats(self) -> Dict[str, Any]:
        buf   = list(self._buffer)
        types = {}
        for e in buf:
            types[e.event_type] = types.get(e.event_type, 0) + 1
        return {
            "buffer_depth":    len(buf),
            "buffer_capacity": _RING_BUFFER_SIZE,
            "total_published": self._published,
            "total_dropped":   self._dropped,
            "subscriber_count": sum(len(v) for v in self._subscribers.values()),
            "event_type_counts": types,
            "backpressure_active": len(buf) >= _BACKPRESSURE_WARN,
        }

    async def flush_to_backend(self) -> int:
        """
        Durability abstraction: in production, drain buffer to Redis Streams
        or a message broker. No-op in memory-only mode.
        Part 12: replace with RedisStreamsBackend.flush()
        """
        return 0


# ── Module-level singleton ─────────────────────────────────────────────────────

_engine: Optional[EventStreamEngine] = None


def get_engine() -> EventStreamEngine:
    global _engine
    if _engine is None:
        _engine = EventStreamEngine()
    return _engine


async def publish(
    event_type: str,
    source: str,
    payload: Optional[Dict[str, Any]] = None,
    severity: str = "info",
) -> InfraEvent:
    return await get_engine().publish(event_type, source, payload, severity)


def recent(limit: int = 50, event_type: Optional[str] = None) -> List[InfraEvent]:
    return get_engine().recent(limit, event_type)


def stats() -> Dict[str, Any]:
    return get_engine().stats()
