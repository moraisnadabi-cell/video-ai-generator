"""
Intelligence Orchestrator.

Bridges the DB (AnalyticsSnapshot, RetentionSnapshot) with the pure
intelligence analyzers and persists results to viral_scores / viral_patterns.
"""
from __future__ import annotations
import logging
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics.retention import RetentionSnapshot
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.intelligence.pattern import ViralPattern
from app.models.intelligence.viral_score import ViralScore
from app.models.social.channel import SocialChannel
from app.models.social.video import SocialVideo
from app.services.analytics.metrics_processor import retention_drop_rate
from app.services.intelligence import (
    hook_analyzer,
    retention_analyzer,
    trend_detector,
    viral_score as vs_engine,
)

logger = logging.getLogger(__name__)


def _platform_str(channel: SocialChannel) -> str:
    p = channel.platform
    return p.value if hasattr(p, "value") else str(p)


# ── Viral Score ───────────────────────────────────────────────────────────────

async def compute_viral_score(
    video: SocialVideo,
    channel: SocialChannel,
    db: AsyncSession,
) -> vs_engine.ViralScoreResult:
    platform = _platform_str(channel)

    snaps_r = await db.execute(
        select(AnalyticsSnapshot)
        .where(AnalyticsSnapshot.video_id == video.id)
        .order_by(desc(AnalyticsSnapshot.collected_at))
        .limit(2)
    )
    snaps = list(snaps_r.scalars().all())

    if not snaps:
        return vs_engine.ViralScoreResult(
            video_id=video.id,
            platform=platform,
            viral_score=0.0,
            confidence=0.0,
            classification="weak",
        )

    latest = snaps[0]

    # View velocity from two consecutive snapshots
    vel = 0.0
    if len(snaps) >= 2:
        older = snaps[1]
        view_diff = (latest.views or 0) - (older.views or 0)
        hrs = (latest.collected_at - older.collected_at).total_seconds() / 3600
        if hrs > 0:
            vel = view_diff / hrs

    # Retention curve for drop-rate
    ret_r = await db.execute(
        select(RetentionSnapshot)
        .where(RetentionSnapshot.video_id == video.id)
        .order_by(RetentionSnapshot.timestamp_second)
    )
    curve = [
        {"timestamp_second": p.timestamp_second, "retention_percentage": p.retention_percentage}
        for p in ret_r.scalars().all()
    ]
    avg_drop = retention_drop_rate(curve) if curve else 0.0

    result = vs_engine.compute(
        video_id=video.id,
        platform=platform,
        views=latest.views or 0,
        likes=latest.likes or 0,
        comments=latest.comments or 0,
        shares=latest.shares or 0,
        completion_rate=latest.completion_rate or 0.0,
        average_view_duration=latest.average_view_duration or 0.0,
        video_duration=float(video.duration_seconds or 0),
        ctr=latest.ctr or 0.0,
        engagement_rate=latest.engagement_rate or 0.0,
        avg_drop_rate=avg_drop,
        view_velocity=vel,
        snapshot_id=latest.id,
    )

    record = ViralScore(
        id=str(uuid.uuid4()),
        video_id=video.id,
        snapshot_id=latest.id,
        channel_id=channel.id,
        platform=platform,
        computed_at=result.computed_at,
        viral_score=result.viral_score,
        confidence=result.confidence,
        classification=result.classification,
        factors=[f.to_dict() for f in result.factors],
        strongest_factors=result.strongest_factors,
        weakest_factors=result.weakest_factors,
    )
    db.add(record)
    await db.commit()

    return result


# ── Retention Analysis ────────────────────────────────────────────────────────

async def analyze_retention(
    video: SocialVideo,
    db: AsyncSession,
) -> retention_analyzer.RetentionAnalysis:
    max_r = await db.execute(
        select(func.max(RetentionSnapshot.collected_at))
        .where(RetentionSnapshot.video_id == video.id)
    )
    max_ts = max_r.scalar()

    if not max_ts:
        return retention_analyzer.analyze([], video.duration_seconds)

    ret_r = await db.execute(
        select(RetentionSnapshot)
        .where(
            RetentionSnapshot.video_id == video.id,
            RetentionSnapshot.collected_at == max_ts,
        )
        .order_by(RetentionSnapshot.timestamp_second)
    )
    curve = [
        {"timestamp_second": p.timestamp_second, "retention_percentage": p.retention_percentage}
        for p in ret_r.scalars().all()
    ]
    return retention_analyzer.analyze(curve, video.duration_seconds)


# ── Pattern Detection ─────────────────────────────────────────────────────────

_CLASS_PATTERNS: Dict[str, tuple] = {
    "strong_hook":    ("strong_hook",    "Strong hook — low early viewer loss",              "positive"),
    "weak_hook":      ("weak_hook",      "Weak hook — high viewer loss in first 15s",        "warning"),
    "cliff_drop":     ("cliff_drop",     "Cliff drop — sudden mass viewer exit detected",    "critical"),
    "late_cta_exit":  ("late_cta_exit",  "Late CTA exit — viewers leave before end",        "warning"),
    "steady_decline": ("steady_decline", "Steady decline — gradual audience loss",           "info"),
    "stable":         ("stable",         "Stable retention — consistent audience throughout", "positive"),
}


async def detect_patterns(
    video: SocialVideo,
    channel: SocialChannel,
    db: AsyncSession,
) -> List[ViralPattern]:
    platform = _platform_str(channel)
    now = datetime.now(timezone.utc)
    patterns: List[ViralPattern] = []

    ret = await analyze_retention(video, db)

    # Classification-level pattern
    if ret.classification in _CLASS_PATTERNS:
        ptype, plabel, severity = _CLASS_PATTERNS[ret.classification]
        patterns.append(ViralPattern(
            id=str(uuid.uuid4()),
            video_id=video.id,
            channel_id=channel.id,
            platform=platform,
            detected_at=now,
            pattern_type=ptype,
            pattern_label=plabel,
            severity=severity,
            confidence=0.8,
            timestamp_second=None,
            metrics={
                "hook_retention":  ret.hook_retention,
                "early_retention": ret.early_retention,
                "completion_rate": ret.completion_rate,
                "avg_drop_rate":   ret.avg_drop_rate,
            },
        ))

    # Individual critical drop points
    for dp in ret.drop_points:
        if dp.severity == "critical":
            patterns.append(ViralPattern(
                id=str(uuid.uuid4()),
                video_id=video.id,
                channel_id=channel.id,
                platform=platform,
                detected_at=now,
                pattern_type="retention_drop",
                pattern_label=dp.label,
                severity="critical",
                confidence=0.9,
                timestamp_second=dp.timestamp_second,
                metrics={
                    "retention_before": dp.retention_before,
                    "retention_after":  dp.retention_after,
                    "drop_magnitude":   dp.drop_magnitude,
                },
            ))

    # Hook pattern
    hook = hook_analyzer.analyze(
        title=video.title or "",
        description=video.description or "",
        early_retention=ret.early_retention if ret.early_retention > 0 else None,
    )
    delta = hook.performance_delta
    hook_severity = (
        "positive" if delta is not None and delta > 5  else
        "warning"  if delta is not None and delta < -5 else
        "info"
    )
    patterns.append(ViralPattern(
        id=str(uuid.uuid4()),
        video_id=video.id,
        channel_id=channel.id,
        platform=platform,
        detected_at=now,
        pattern_type=f"hook_{hook.primary_hook}",
        pattern_label=f"{hook.primary_hook.replace('_', ' ').title()} hook detected",
        severity=hook_severity,
        confidence=0.75,
        timestamp_second=None,
        metrics={
            "hook_types":         hook.hook_types,
            "expected_retention": hook.expected_retention,
            "actual_retention":   hook.actual_retention,
            "performance_delta":  hook.performance_delta,
        },
    ))

    for p in patterns:
        db.add(p)
    await db.commit()

    return patterns


# ── Channel Trends ────────────────────────────────────────────────────────────

async def analyze_channel_trends(
    channel: SocialChannel,
    db: AsyncSession,
) -> trend_detector.ChannelTrend:
    platform = _platform_str(channel)

    snaps_r = await db.execute(
        select(AnalyticsSnapshot)
        .where(AnalyticsSnapshot.channel_id == channel.id)
        .order_by(AnalyticsSnapshot.collected_at)
    )
    snaps = list(snaps_r.scalars().all())

    # Aggregate per calendar day (average across all videos that day)
    by_day: Dict[str, List[AnalyticsSnapshot]] = defaultdict(list)
    for s in snaps:
        by_day[s.collected_at.strftime("%Y-%m-%d")].append(s)

    def _avg(day_snaps: List[AnalyticsSnapshot], field: str) -> float:
        vals = [getattr(s, field) or 0 for s in day_snaps]
        return sum(vals) / len(vals) if vals else 0.0

    aggregated = [
        {
            "collected_at":    day_snaps[0].collected_at,
            "views":           _avg(day_snaps, "views"),
            "engagement_rate": _avg(day_snaps, "engagement_rate"),
            "completion_rate": _avg(day_snaps, "completion_rate"),
            "ctr":             _avg(day_snaps, "ctr"),
        }
        for day_key in sorted(by_day)
        for day_snaps in [by_day[day_key]]
    ]

    return trend_detector.analyze_channel(channel.id, platform, aggregated)


# ── Video Rankings ────────────────────────────────────────────────────────────

async def get_video_rankings(
    channel: SocialChannel,
    db: AsyncSession,
    limit: int = 10,
    order: str = "desc",
) -> List[Dict[str, Any]]:
    vids_r = await db.execute(
        select(SocialVideo).where(SocialVideo.channel_id == channel.id)
    )
    videos = list(vids_r.scalars().all())

    ranked = []
    for video in videos:
        vs_r = await db.execute(
            select(ViralScore)
            .where(ViralScore.video_id == video.id)
            .order_by(desc(ViralScore.computed_at))
            .limit(1)
        )
        vs = vs_r.scalar_one_or_none()

        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == video.id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()

        ranked.append({
            "video_id":        video.id,
            "title":           video.title or "",
            "viral_score":     vs.viral_score if vs else 0.0,
            "classification":  vs.classification if vs else "unknown",
            "computed_at":     vs.computed_at.isoformat() if vs else None,
            "views":           snap.views if snap else 0,
            "engagement_rate": snap.engagement_rate if snap else 0.0,
            "completion_rate": snap.completion_rate if snap else 0.0,
        })

    ranked.sort(key=lambda x: x["viral_score"], reverse=(order == "desc"))
    return ranked[:limit]
