"""
Real-Time Cognitive Intelligence Layer — API routes (Phase 8).

GET  /realtime/state                    — latest cognitive state for a channel
GET  /realtime/alerts                   — strategic alerts (with mark-read)
POST /realtime/alerts/mark-read         — mark alerts as read
GET  /realtime/drift-signals            — active drift signals
POST /realtime/events/publish           — publish analytics update event
GET  /realtime/consensus/live           — live consensus summary
GET  /realtime/events/history           — recent event history

Safety:
  - No auto-publishing or content mutation
  - All outputs are advisory / informational
  - Human approval preserved via agent layer
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.realtime.events import (
    CognitiveStateSnapshot,
    DriftSignal,
    RealtimeEvent,
    StrategicAlert,
)
from app.models.social.channel import SocialChannel
from app.schemas.realtime.responses import (
    AlertOut,
    AlertsOut,
    CognitiveStateOut,
    DriftSignalOut,
    DriftSignalsOut,
    EventHistoryOut,
    EventOut,
    LiveConsensusOut,
    MarkReadOut,
    MarkReadRequest,
    PublishEventOut,
    PublishEventRequest,
)
from app.services.realtime.analytics_stream import process_analytics_update
from app.services.realtime.drift_detector import detect as detect_drift

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/realtime", tags=["Real-Time Intelligence"])


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _channel_or_404(channel_id: str, db: AsyncSession) -> SocialChannel:
    r = await db.execute(
        select(SocialChannel).where(SocialChannel.id == channel_id)
    )
    ch = r.scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    return ch


def _platform_str(channel: SocialChannel) -> str:
    p = channel.platform
    return p.value if hasattr(p, "value") else str(p)


# ── GET /realtime/state ───────────────────────────────────────────────────────

@router.get(
    "/state",
    response_model=CognitiveStateOut,
    summary="Latest cognitive state for a channel",
)
async def get_realtime_state(
    channel_id: str = Query(..., description="Channel UUID"),
    db: AsyncSession = Depends(get_db),
) -> CognitiveStateOut:
    """
    Returns the most recent CognitiveStateSnapshot for the channel.
    If none exists yet, triggers a fresh computation.
    """
    await _channel_or_404(channel_id, db)

    r = await db.execute(
        select(CognitiveStateSnapshot)
        .where(CognitiveStateSnapshot.channel_id == channel_id)
        .order_by(desc(CognitiveStateSnapshot.created_at))
        .limit(1)
    )
    snapshot = r.scalar_one_or_none()

    if snapshot is None:
        # No state yet — build one now
        from app.models.social.channel import SocialChannel as _SC
        ch = await _channel_or_404(channel_id, db)
        platform = _platform_str(ch)

        from app.services.realtime.cognitive_state import refresh as refresh_state
        snapshot = await refresh_state(
            channel_id=channel_id,
            platform=platform,
            db=db,
            events_processed=0,
        )
        await db.commit()

    return CognitiveStateOut.model_validate(snapshot)


# ── GET /realtime/alerts ──────────────────────────────────────────────────────

@router.get(
    "/alerts",
    response_model=AlertsOut,
    summary="Strategic alerts for a channel",
)
async def get_alerts(
    channel_id: str = Query(..., description="Channel UUID"),
    unread_only: bool = Query(False, description="Return only unread alerts"),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> AlertsOut:
    await _channel_or_404(channel_id, db)

    query = (
        select(StrategicAlert)
        .where(StrategicAlert.channel_id == channel_id)
        .order_by(desc(StrategicAlert.created_at))
        .limit(limit)
    )
    if unread_only:
        query = query.where(StrategicAlert.is_read == False)

    r = await db.execute(query)
    alerts = list(r.scalars().all())

    unread_r = await db.execute(
        select(func.count(StrategicAlert.id))
        .where(
            StrategicAlert.channel_id == channel_id,
            StrategicAlert.is_read == False,
        )
    )
    unread_total = unread_r.scalar() or 0

    return AlertsOut(
        channel_id=channel_id,
        total_unread=unread_total,
        alerts=[AlertOut.model_validate(a) for a in alerts],
    )


# ── POST /realtime/alerts/mark-read ──────────────────────────────────────────

@router.post(
    "/alerts/mark-read",
    response_model=MarkReadOut,
    summary="Mark strategic alerts as read",
)
async def mark_alerts_read(
    body: MarkReadRequest,
    channel_id: str = Query(..., description="Channel UUID"),
    db: AsyncSession = Depends(get_db),
) -> MarkReadOut:
    await _channel_or_404(channel_id, db)

    if not body.alert_ids:
        return MarkReadOut(marked_count=0, message="No alert IDs provided.")

    result = await db.execute(
        update(StrategicAlert)
        .where(
            StrategicAlert.channel_id == channel_id,
            StrategicAlert.id.in_(body.alert_ids),
        )
        .values(is_read=True)
    )
    await db.commit()
    count = result.rowcount or 0

    return MarkReadOut(
        marked_count=count,
        message=f"{count} alert(s) marked as read.",
    )


# ── GET /realtime/drift-signals ───────────────────────────────────────────────

@router.get(
    "/drift-signals",
    response_model=DriftSignalsOut,
    summary="Active drift signals for a channel",
)
async def get_drift_signals(
    channel_id: str = Query(..., description="Channel UUID"),
    active_only: bool = Query(True, description="Only return active (non-superseded) signals"),
    db: AsyncSession = Depends(get_db),
) -> DriftSignalsOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)

    query = (
        select(DriftSignal)
        .where(DriftSignal.channel_id == channel_id)
        .order_by(desc(DriftSignal.detected_at))
    )
    if active_only:
        query = query.where(DriftSignal.is_active == True)

    r = await db.execute(query)
    signals = list(r.scalars().all())

    # Compute overall severity from active signals
    magnitudes = [s.magnitude for s in signals if s.is_active]
    if any(m < -0.30 for m in magnitudes):
        severity = "severe"
    elif sum(1 for m in magnitudes if m < -0.10) >= 2:
        severity = "moderate"
    elif magnitudes:
        severity = "mild"
    else:
        severity = "none"

    return DriftSignalsOut(
        channel_id=channel_id,
        platform=platform,
        total_active=len([s for s in signals if s.is_active]),
        signals=[DriftSignalOut.model_validate(s) for s in signals],
        overall_drift_severity=severity,
        generated_at=datetime.now(timezone.utc),
    )


# ── POST /realtime/events/publish ─────────────────────────────────────────────

@router.post(
    "/events/publish",
    response_model=PublishEventOut,
    summary="Publish an analytics update event",
)
async def publish_event(
    body: PublishEventRequest,
    db: AsyncSession = Depends(get_db),
) -> PublishEventOut:
    """
    Accepts an analytics payload, persists it, emits derived events to
    the event bus, and triggers live reactions if warranted.
    """
    # Validate channel exists (soft: don't 404 on missing channel for streaming sources)
    r = await db.execute(
        select(SocialChannel).where(SocialChannel.id == body.channel_id)
    )
    channel = r.scalar_one_or_none()
    channel_known = channel is not None

    result = await process_analytics_update(
        channel_id=body.channel_id,
        platform=body.platform,
        payload=body.payload,
        db=db,
    )

    event_id = result.get("event_id", "")
    events_emitted = result.get("events_emitted", [])

    return PublishEventOut(
        event_id=event_id,
        event_type=body.event_type,
        channel_id=body.channel_id,
        queued=bool(events_emitted),
        message=(
            f"Event persisted. Derived events emitted: {events_emitted}."
            if events_emitted
            else "Event persisted. No derived events emitted (thresholds not met)."
        ),
    )


# ── GET /realtime/consensus/live ──────────────────────────────────────────────

@router.get(
    "/consensus/live",
    response_model=LiveConsensusOut,
    summary="Live consensus snapshot for a channel",
)
async def get_live_consensus(
    channel_id: str = Query(..., description="Channel UUID"),
    db: AsyncSession = Depends(get_db),
) -> LiveConsensusOut:
    """
    Returns the latest cognitive state combined with active drift signals
    and unread alert count — a complete real-time overview.
    """
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)

    # Latest cognitive state
    state_r = await db.execute(
        select(CognitiveStateSnapshot)
        .where(CognitiveStateSnapshot.channel_id == channel_id)
        .order_by(desc(CognitiveStateSnapshot.created_at))
        .limit(1)
    )
    state = state_r.scalar_one_or_none()

    # Active drift signals (top 5 by confidence)
    drift_r = await db.execute(
        select(DriftSignal)
        .where(
            DriftSignal.channel_id == channel_id,
            DriftSignal.is_active == True,
        )
        .order_by(desc(DriftSignal.confidence))
        .limit(5)
    )
    drift_signals = list(drift_r.scalars().all())

    # Unread alerts count
    unread_r = await db.execute(
        select(func.count(StrategicAlert.id))
        .where(
            StrategicAlert.channel_id == channel_id,
            StrategicAlert.is_read == False,
        )
    )
    unread_total = unread_r.scalar() or 0

    return LiveConsensusOut(
        channel_id=channel_id,
        platform=platform,
        strategic_direction=state.strategic_direction if state else "maintain",
        urgency_level=state.urgency_level if state else "low",
        consensus_confidence=state.consensus_confidence if state else 0.0,
        agent_agreement_score=state.agent_agreement_score if state else 0.0,
        active_priorities=state.active_priorities if state else [],
        top_drift_signals=[DriftSignalOut.model_validate(s) for s in drift_signals],
        unread_alerts=unread_total,
        last_state_at=state.created_at if state else None,
        generated_at=datetime.now(timezone.utc),
    )


# ── GET /realtime/events/history ──────────────────────────────────────────────

@router.get(
    "/events/history",
    response_model=EventHistoryOut,
    summary="Recent event history for a channel",
)
async def get_event_history(
    channel_id: str = Query(..., description="Channel UUID"),
    event_type: Optional[str] = Query(None, description="Filter by event type"),
    limit: int = Query(50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> EventHistoryOut:
    await _channel_or_404(channel_id, db)

    query = (
        select(RealtimeEvent)
        .where(RealtimeEvent.channel_id == channel_id)
        .order_by(desc(RealtimeEvent.created_at))
        .limit(limit)
    )
    if event_type:
        query = query.where(RealtimeEvent.event_type == event_type)

    r = await db.execute(query)
    events = list(r.scalars().all())

    count_r = await db.execute(
        select(func.count(RealtimeEvent.id))
        .where(RealtimeEvent.channel_id == channel_id)
    )
    total = count_r.scalar() or 0

    return EventHistoryOut(
        channel_id=channel_id,
        total=total,
        events=[EventOut.model_validate(e) for e in events],
    )
