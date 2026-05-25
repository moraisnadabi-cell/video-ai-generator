"""
Cognitive State Manager — DB-accessing service.

Maintains the channel's current reasoning state by:
  1. Running drift detection on latest performance data
  2. Persisting DriftSignal records for significant signals
  3. Computing urgency level from drift + unread alerts
  4. Persisting a CognitiveStateSnapshot
  5. Returning the snapshot

Does NOT dispatch agents (live_reactions.py does that).
Does NOT modify adaptive profiles or publish content.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.realtime.events import (
    CognitiveStateSnapshot,
    DriftSignal,
    RealtimeEvent,
    StrategicAlert,
)
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.social.video import SocialVideo
from app.models.adaptive.channel_profile import AdaptiveChannelProfile
from app.services.realtime.drift_detector import detect as detect_drift, DriftDetectionResult
from app.services.realtime.alerting_engine import evaluate_drift_signals

logger = logging.getLogger(__name__)


# ── Data helpers ──────────────────────────────────────────────────────────────

async def _fetch_performances(
    channel_id: str,
    db: AsyncSession,
    limit: int = 30,
) -> List[Dict[str, Any]]:
    vids_r = await db.execute(
        select(SocialVideo)
        .where(SocialVideo.channel_id == channel_id)
        .order_by(desc(SocialVideo.published_at))
        .limit(limit)
    )
    videos = list(vids_r.scalars().all())

    performances: List[Dict[str, Any]] = []
    for video in videos:
        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == video.id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()
        performances.append({
            "video_id":         video.id,
            "title":            video.title or "",
            "published_at":     video.published_at,
            "duration_seconds": video.duration_seconds,
            "views":            snap.views if snap else None,
            "completion_rate":  snap.completion_rate if snap else None,
            "engagement_rate":  snap.engagement_rate if snap else None,
            "viral_score":      None,  # populated below if needed
        })
    return performances


async def _persist_drift_signals(
    channel_id: str,
    platform: str,
    drift_result: DriftDetectionResult,
    db: AsyncSession,
) -> None:
    # Deactivate previous active signals of same types
    for signal in drift_result.significant_signals():
        await db.execute(
            DriftSignal.__table__.update()
            .where(
                DriftSignal.channel_id == channel_id,
                DriftSignal.drift_type == signal.drift_type,
                DriftSignal.is_active == True,
            )
            .values(is_active=False)
        )
        record = DriftSignal(
            channel_id=channel_id,
            platform=platform,
            drift_type=signal.drift_type,
            magnitude=signal.magnitude,
            confidence=signal.confidence,
            description=signal.description,
            window_size=signal.window_size,
            is_active=True,
        )
        db.add(record)


def _compute_urgency(
    drift_result: DriftDetectionResult,
    unread_alert_count: int,
    unread_critical_count: int,
) -> str:
    if unread_critical_count >= 1 or drift_result.overall_severity == "severe":
        return "critical"
    if (drift_result.overall_severity == "moderate"
            or unread_alert_count >= 3):
        return "high"
    if drift_result.overall_severity == "mild" or unread_alert_count >= 1:
        return "medium"
    return "low"


# ── Main public function ──────────────────────────────────────────────────────

async def refresh(
    channel_id: str,
    platform: str,
    db: AsyncSession,
    events_processed: int = 0,
) -> CognitiveStateSnapshot:
    """
    Recompute and persist the cognitive state for a channel.
    Returns the new CognitiveStateSnapshot (already added to session, not yet committed).
    """
    # 1. Fetch performance data
    performances = await _fetch_performances(channel_id, db)

    # 2. Run drift detection (pure)
    drift_result = detect_drift(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
    )

    # 3. Persist drift signals
    await _persist_drift_signals(channel_id, platform, drift_result, db)

    # 4. Evaluate alerts from drift
    await evaluate_drift_signals(channel_id, platform, drift_result.significant_signals(), db)
    await db.flush()

    # 5. Count unread alerts
    unread_r = await db.execute(
        select(func.count(StrategicAlert.id))
        .where(
            StrategicAlert.channel_id == channel_id,
            StrategicAlert.is_read == False,
        )
    )
    unread_total = unread_r.scalar() or 0

    critical_r = await db.execute(
        select(func.count(StrategicAlert.id))
        .where(
            StrategicAlert.channel_id == channel_id,
            StrategicAlert.is_read == False,
            StrategicAlert.severity == "critical",
        )
    )
    unread_critical = critical_r.scalar() or 0

    # 6. Get channel profile for dominant_hook
    prof_r = await db.execute(
        select(AdaptiveChannelProfile)
        .where(AdaptiveChannelProfile.channel_id == channel_id)
    )
    profile = prof_r.scalar_one_or_none()
    dominant_hook = profile.preferred_hook_type if profile else None

    # 7. Try to pull latest consensus scores from agent_analysis_runs
    agent_agreement = 0.0
    consensus_conf  = 0.0
    strategic_dir   = "maintain"
    active_priorities: List[str] = []
    try:
        from app.models.agents.memory import AgentAnalysisRun
        run_r = await db.execute(
            select(AgentAnalysisRun)
            .where(
                AgentAnalysisRun.channel_id == channel_id,
                AgentAnalysisRun.status == "completed",
            )
            .order_by(desc(AgentAnalysisRun.created_at))
            .limit(1)
        )
        run = run_r.scalar_one_or_none()
        if run:
            agent_agreement = run.agent_agreement_score or 0.0
            consensus_conf  = run.consensus_confidence or 0.0
            strategic_dir   = run.strategic_direction or "maintain"
            summary = run.consensus_summary or {}
            active_priorities = summary.get("priority_actions", [])[:5]
    except Exception:
        pass

    # 8. Build drift summary
    drift_summary = {
        "overall_severity": drift_result.overall_severity,
        "significant_count": len(drift_result.significant_signals()),
        "signals": [
            {"type": s.drift_type, "magnitude": s.magnitude, "confidence": s.confidence}
            for s in drift_result.significant_signals()
        ],
    }

    # 9. Compute urgency
    urgency = _compute_urgency(drift_result, unread_total, unread_critical)

    # 10. Persist snapshot
    snapshot = CognitiveStateSnapshot(
        channel_id=channel_id,
        platform=platform,
        strategic_direction=strategic_dir,
        urgency_level=urgency,
        active_priorities=active_priorities,
        dominant_hook=dominant_hook,
        agent_agreement_score=agent_agreement,
        consensus_confidence=consensus_conf,
        drift_summary=drift_summary,
        events_processed=events_processed,
    )
    db.add(snapshot)
    await db.flush()

    logger.info(
        "[CognitiveState] channel=%s urgency=%s direction=%s drift=%s",
        channel_id, urgency, strategic_dir, drift_result.overall_severity,
    )
    return snapshot
