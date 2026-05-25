"""
Performance Memory System.

The single DB-access layer for the adaptive engine.  All other adaptive
services are pure; this one owns all reads and writes to:
  • AdaptiveChannelProfile
  • LearningSignal

Provides:
  record_signal()          — save a new learning signal
  get_channel_signals()    — fetch signals for a channel
  get_or_create_profile()  — fetch (or initialise) the adaptive profile
  update_profile()         — persist updated adaptive parameters to profile
  summarise_memory()       — aggregate signals into a readable memory snapshot
"""
from __future__ import annotations
import logging
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.adaptive.channel_profile import AdaptiveChannelProfile
from app.models.adaptive.learning_signal import LearningSignal
from app.models.social.channel import SocialChannel

logger = logging.getLogger(__name__)

# How many recent signals to load for active learning
_MAX_SIGNALS = 200


# ── Write ─────────────────────────────────────────────────────────────────────

async def record_signal(
    channel_id: str,
    platform: str,
    signal_type: str,
    signal_value: float,
    context: Dict[str, Any],
    video_id: Optional[str],
    db: AsyncSession,
) -> LearningSignal:
    """Persist a single learning signal."""
    signal = LearningSignal(
        id=str(uuid.uuid4()),
        channel_id=channel_id,
        video_id=video_id,
        platform=platform,
        signal_type=signal_type,
        signal_value=signal_value,
        context=context,
        recorded_at=datetime.now(timezone.utc),
    )
    db.add(signal)
    await db.commit()
    logger.debug(
        "[PerformanceMemory] signal recorded | channel=%s type=%s value=%.3f",
        channel_id, signal_type, signal_value,
    )
    return signal


# ── Read ──────────────────────────────────────────────────────────────────────

async def get_channel_signals(
    channel_id: str,
    db: AsyncSession,
    signal_type: Optional[str] = None,
    limit: int = _MAX_SIGNALS,
) -> List[Dict[str, Any]]:
    """Fetch recent learning signals for a channel as plain dicts."""
    q = (
        select(LearningSignal)
        .where(LearningSignal.channel_id == channel_id)
        .order_by(desc(LearningSignal.recorded_at))
        .limit(limit)
    )
    if signal_type:
        q = q.where(LearningSignal.signal_type == signal_type)
    r = await db.execute(q)
    signals = r.scalars().all()
    return [
        {
            "id":           s.id,
            "signal_type":  s.signal_type,
            "signal_value": s.signal_value,
            "context":      s.context,
            "recorded_at":  s.recorded_at,
            "video_id":     s.video_id,
        }
        for s in signals
    ]


async def get_or_create_profile(
    channel_id: str,
    platform: str,
    db: AsyncSession,
) -> AdaptiveChannelProfile:
    """Return existing profile or create a default one."""
    r = await db.execute(
        select(AdaptiveChannelProfile)
        .where(AdaptiveChannelProfile.channel_id == channel_id)
    )
    profile = r.scalar_one_or_none()
    if profile:
        return profile

    profile = AdaptiveChannelProfile(
        id=str(uuid.uuid4()),
        channel_id=channel_id,
        platform=platform,
    )
    db.add(profile)
    await db.commit()
    logger.info("[PerformanceMemory] new adaptive profile created | channel=%s", channel_id)
    return profile


async def update_profile(
    profile: AdaptiveChannelProfile,
    hook_style: str,
    hook_confidence: float,
    pacing_style: str,
    intro_style: str,
    emotional_intensity: str,
    cta_timing_pct: float,
    ideal_duration_min: Optional[int],
    ideal_duration_max: Optional[int],
    script_parameters: Dict[str, Any],
    performance_signals: Dict[str, Any],
    db: AsyncSession,
) -> AdaptiveChannelProfile:
    """Persist updated adaptive parameters to the channel profile."""
    profile.preferred_hook_type = hook_style
    profile.hook_confidence      = hook_confidence
    profile.pacing_style         = pacing_style
    profile.intro_style          = intro_style
    profile.emotional_intensity  = emotional_intensity
    profile.cta_timing_pct       = cta_timing_pct
    profile.ideal_duration_min   = ideal_duration_min
    profile.ideal_duration_max   = ideal_duration_max
    profile.script_parameters    = script_parameters
    profile.performance_signals  = performance_signals
    profile.learning_cycles      = (profile.learning_cycles or 0) + 1
    profile.last_refreshed_at    = datetime.now(timezone.utc)
    await db.commit()
    logger.info(
        "[PerformanceMemory] profile updated | channel=%s hook=%s pacing=%s cycles=%d",
        profile.channel_id, hook_style, pacing_style, profile.learning_cycles,
    )
    return profile


# ── Summarise ────────────────────────────────────────────────────────────────

async def summarise_memory(
    channel_id: str,
    db: AsyncSession,
) -> Dict[str, Any]:
    """Aggregate signals into a memory snapshot for API responses."""
    # Total count per type
    count_r = await db.execute(
        select(LearningSignal.signal_type, func.count(LearningSignal.id))
        .where(LearningSignal.channel_id == channel_id)
        .group_by(LearningSignal.signal_type)
    )
    signals_by_type: Dict[str, int] = {row[0]: row[1] for row in count_r.all()}
    total = sum(signals_by_type.values())

    # Best hook type from hook_performance signals
    hook_signals = await get_channel_signals(channel_id, db, signal_type="hook_performance", limit=50)
    by_hook: Dict[str, List[float]] = defaultdict(list)
    for s in hook_signals:
        ht = s.get("context", {}).get("hook_type", "unknown")
        by_hook[ht].append(s["signal_value"])
    best_hook = None
    if by_hook:
        best_hook = max(by_hook, key=lambda k: sum(by_hook[k]) / len(by_hook[k]))

    # Best duration bucket
    dur_signals = await get_channel_signals(channel_id, db, signal_type="duration_fit", limit=50)
    by_bucket: Dict[str, List[float]] = defaultdict(list)
    for s in dur_signals:
        bucket = s.get("context", {}).get("duration_bucket", "unknown")
        by_bucket[bucket].append(s["signal_value"])
    best_duration = None
    if by_bucket:
        best_duration = max(by_bucket, key=lambda k: sum(by_bucket[k]) / len(by_bucket[k]))

    # Average viral score
    vs_signals = await get_channel_signals(channel_id, db, signal_type="viral_score", limit=20)
    avg_viral = (
        sum(s["signal_value"] for s in vs_signals) / len(vs_signals)
        if vs_signals else 0.0
    )

    # Recent signals (last 10)
    recent = await get_channel_signals(channel_id, db, limit=10)

    return {
        "total_signals":    total,
        "signals_by_type":  signals_by_type,
        "recent_signals":   recent,
        "best_hook":        best_hook,
        "best_duration":    best_duration,
        "avg_viral_score":  round(avg_viral, 1),
    }
