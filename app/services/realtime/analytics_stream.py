"""
Analytics Stream Processor.

Receives incoming analytics payloads (from route POST /events/publish),
persists them as RealtimeEvent records, then emits typed events to the bus
so other components can react.

Pure processing — no agent dispatch here (that's live_reactions.py).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.realtime.events import RealtimeEvent
from app.services.realtime.event_bus import BusEvent, get_bus

logger = logging.getLogger(__name__)

# Event types emitted by this processor
EVENT_ANALYTICS_UPDATE   = "analytics_update"
EVENT_ENGAGEMENT_SPIKE   = "engagement_spike"
EVENT_RETENTION_DROP     = "retention_drop"
EVENT_VIRAL_SURGE        = "viral_surge"

# Thresholds for derived events
_ENGAGEMENT_SPIKE_THRESHOLD = 0.08   # 8% engagement rate
_RETENTION_DROP_THRESHOLD   = 0.40   # 40% completion rate
_VIRAL_SURGE_THRESHOLD      = 70.0   # viral score ≥ 70


async def process_analytics_update(
    channel_id: str,
    platform: str,
    payload: Dict[str, Any],
    db: AsyncSession,
) -> Dict[str, Any]:
    """
    Persist an analytics update event and emit derived events to the bus.

    payload expected keys (all optional, taken from what's available):
      views, completion_rate, engagement_rate, viral_score, video_id, source
    """
    bus = get_bus()
    now = datetime.now(timezone.utc)
    source = payload.get("source", "api")
    results: Dict[str, Any] = {"events_emitted": [], "persisted": False}

    # Persist raw event
    event_record = RealtimeEvent(
        channel_id=channel_id,
        platform=platform,
        event_type=EVENT_ANALYTICS_UPDATE,
        source=source,
        payload=payload,
        processed=False,
    )
    db.add(event_record)
    await db.flush()
    results["event_id"] = event_record.id
    results["persisted"] = True

    # Emit base analytics_update to bus (throttled 30s by default)
    base_event = await bus.publish(
        channel_id=channel_id,
        platform=platform,
        event_type=EVENT_ANALYTICS_UPDATE,
        source="analytics_stream",
        payload={**payload, "db_event_id": event_record.id},
        throttle_seconds=30,
        event_id=event_record.id,
    )
    if base_event:
        results["events_emitted"].append(EVENT_ANALYTICS_UPDATE)

    # Derived: engagement spike
    eng = payload.get("engagement_rate")
    if eng is not None and eng >= _ENGAGEMENT_SPIKE_THRESHOLD:
        ev = await bus.publish(
            channel_id=channel_id,
            platform=platform,
            event_type=EVENT_ENGAGEMENT_SPIKE,
            source="analytics_stream",
            payload={"engagement_rate": eng, "video_id": payload.get("video_id")},
            throttle_seconds=300,  # max once per 5 min
        )
        if ev:
            results["events_emitted"].append(EVENT_ENGAGEMENT_SPIKE)

    # Derived: retention drop
    comp = payload.get("completion_rate")
    if comp is not None and comp < _RETENTION_DROP_THRESHOLD:
        ev = await bus.publish(
            channel_id=channel_id,
            platform=platform,
            event_type=EVENT_RETENTION_DROP,
            source="analytics_stream",
            payload={"completion_rate": comp, "video_id": payload.get("video_id")},
            throttle_seconds=300,
        )
        if ev:
            results["events_emitted"].append(EVENT_RETENTION_DROP)

    # Derived: viral surge
    vs = payload.get("viral_score")
    if vs is not None and vs >= _VIRAL_SURGE_THRESHOLD:
        ev = await bus.publish(
            channel_id=channel_id,
            platform=platform,
            event_type=EVENT_VIRAL_SURGE,
            source="analytics_stream",
            payload={"viral_score": vs, "video_id": payload.get("video_id")},
            throttle_seconds=600,  # max once per 10 min
        )
        if ev:
            results["events_emitted"].append(EVENT_VIRAL_SURGE)

    # Mark processed
    event_record.processed = True
    await db.commit()

    logger.info(
        "[AnalyticsStream] channel=%s platform=%s events_emitted=%s",
        channel_id, platform, results["events_emitted"],
    )
    return results
