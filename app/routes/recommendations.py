"""
Recommendation Intelligence Engine — API routes.

GET  /recommendations/channels/{channel_id}
GET  /recommendations/videos/{video_id}
GET  /recommendations/channels/{channel_id}/hooks
GET  /recommendations/channels/{channel_id}/posting-strategy
GET  /recommendations/channels/{channel_id}/duration-advice
GET  /recommendations/channels/{channel_id}/cta-analysis
"""
from __future__ import annotations
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.analytics.retention import RetentionSnapshot
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.intelligence.viral_score import ViralScore
from app.models.intelligence.pattern import ViralPattern
from app.models.recommendation.recommendation import (
    CreatorRecommendation,
    RecommendationSession,
)
from app.models.social.channel import SocialChannel
from app.models.social.video import SocialVideo
from app.schemas.recommendation.responses import (
    ChannelRecommendationsOut,
    CTAAnalysisOut,
    DurationAdviceOut,
    HookRecommendationOut,
    PostingStrategyOut,
    RecommendationOut,
    VideoRecommendationsOut,
)
from app.services.recommendation import (
    cta_optimizer,
    duration_advisor,
    hook_recommender,
    insight_generator,
    posting_strategy,
    recommendation_engine,
)
from app.services.recommendation.recommendation_engine import Recommendation

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/recommendations", tags=["Recommendation Intelligence"])


# ── Shared helpers ────────────────────────────────────────────────────────────

async def _channel_or_404(channel_id: str, db: AsyncSession) -> SocialChannel:
    r = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
    ch = r.scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    return ch


async def _video_or_404(video_id: str, db: AsyncSession) -> SocialVideo:
    r = await db.execute(select(SocialVideo).where(SocialVideo.id == video_id))
    v = r.scalar_one_or_none()
    if not v:
        raise HTTPException(status_code=404, detail="Video not found")
    return v


def _platform_str(channel: SocialChannel) -> str:
    p = channel.platform
    return p.value if hasattr(p, "value") else str(p)


def _rec_to_out(r: Recommendation) -> RecommendationOut:
    return RecommendationOut(
        id=r.id,
        recommendation_type=r.recommendation_type,
        title=r.title,
        description=r.description,
        priority=r.priority,
        confidence=r.confidence,
        platform=r.platform,
        channel_id=r.channel_id,
        video_id=r.video_id,
        supporting_metrics=r.supporting_metrics,
        generated_at=r.generated_at,
        is_active=True,
    )


async def _persist_recs(
    recs: List[Recommendation],
    channel: SocialChannel,
    platform: str,
    context_summary: Dict[str, Any],
    db: AsyncSession,
) -> str:
    """Persist recommendations to DB, return session_id."""
    session_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    session = RecommendationSession(
        id=session_id,
        channel_id=channel.id,
        platform=platform,
        generated_at=now,
        recommendation_count=len(recs),
        context_summary=context_summary,
    )
    db.add(session)

    for r in recs:
        record = CreatorRecommendation(
            id=r.id,
            session_id=session_id,
            channel_id=r.channel_id,
            video_id=r.video_id,
            platform=r.platform,
            recommendation_type=r.recommendation_type,
            title=r.title,
            description=r.description,
            priority=r.priority,
            confidence=r.confidence,
            supporting_metrics=r.supporting_metrics,
            generated_at=r.generated_at,
            is_active=True,
        )
        db.add(record)

    await db.commit()
    return session_id


# ── Data fetch helpers ────────────────────────────────────────────────────────

async def _latest_snapshot(video_id: str, db: AsyncSession) -> Optional[Dict[str, Any]]:
    r = await db.execute(
        select(AnalyticsSnapshot)
        .where(AnalyticsSnapshot.video_id == video_id)
        .order_by(desc(AnalyticsSnapshot.collected_at))
        .limit(1)
    )
    s = r.scalar_one_or_none()
    if not s:
        return None
    return {
        "views":              s.views,
        "likes":              s.likes,
        "comments":           s.comments,
        "shares":             s.shares,
        "completion_rate":    s.completion_rate,
        "engagement_rate":    s.engagement_rate,
        "ctr":                s.ctr,
        "average_view_duration": s.average_view_duration,
    }


async def _latest_viral_score(video_id: str, db: AsyncSession) -> Optional[Dict[str, Any]]:
    r = await db.execute(
        select(ViralScore)
        .where(ViralScore.video_id == video_id)
        .order_by(desc(ViralScore.computed_at))
        .limit(1)
    )
    v = r.scalar_one_or_none()
    if not v:
        return None
    return {
        "viral_score":       v.viral_score,
        "classification":    v.classification,
        "confidence":        v.confidence,
        "factors":           v.factors,
        "strongest_factors": v.strongest_factors,
        "weakest_factors":   v.weakest_factors,
    }


async def _latest_retention_analysis(video_id: str, db: AsyncSession) -> Optional[Dict[str, Any]]:
    """Run retention analysis inline from DB data."""
    from app.services.intelligence.orchestrator import analyze_retention
    from app.models.social.video import SocialVideo as V
    r = await db.execute(select(V).where(V.id == video_id))
    video = r.scalar_one_or_none()
    if not video:
        return None
    from app.services.intelligence import retention_analyzer
    max_r = await db.execute(
        select(func.max(RetentionSnapshot.collected_at))
        .where(RetentionSnapshot.video_id == video_id)
    )
    max_ts = max_r.scalar()
    if not max_ts:
        return None
    pts_r = await db.execute(
        select(RetentionSnapshot)
        .where(
            RetentionSnapshot.video_id == video_id,
            RetentionSnapshot.collected_at == max_ts,
        )
        .order_by(RetentionSnapshot.timestamp_second)
    )
    curve = [
        {"timestamp_second": p.timestamp_second, "retention_percentage": p.retention_percentage}
        for p in pts_r.scalars().all()
    ]
    ra = retention_analyzer.analyze(curve, video.duration_seconds)
    return ra.to_dict()


async def _channel_trend(channel_id: str, platform: str, db: AsyncSession) -> Optional[Dict[str, Any]]:
    from app.services.intelligence import trend_detector
    from collections import defaultdict
    snaps_r = await db.execute(
        select(AnalyticsSnapshot)
        .where(AnalyticsSnapshot.channel_id == channel_id)
        .order_by(AnalyticsSnapshot.collected_at)
    )
    snaps = list(snaps_r.scalars().all())
    if len(snaps) < 3:
        return None
    by_day: Dict[str, list] = defaultdict(list)
    for s in snaps:
        by_day[s.collected_at.strftime("%Y-%m-%d")].append(s)

    def _avg(day_snaps, field):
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
    result = trend_detector.analyze_channel(channel_id, platform, aggregated)
    return result.to_dict()


# ── GET /recommendations/channels/{channel_id} ───────────────────────────────

@router.get("/channels/{channel_id}", response_model=ChannelRecommendationsOut)
async def channel_recommendations(
    channel_id: str,
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Generate and persist full channel-level recommendations."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    # Get latest video with data for per-video signals
    vids_r = await db.execute(
        select(SocialVideo)
        .where(SocialVideo.channel_id == channel_id)
        .order_by(desc(SocialVideo.published_at))
        .limit(10)
    )
    videos = list(vids_r.scalars().all())

    # Use most-recent video with a snapshot for retention/viral signals
    retention_data = None
    snapshot_data  = None
    viral_data     = None
    for v in videos:
        if not retention_data:
            retention_data = await _latest_retention_analysis(v.id, db)
        if not snapshot_data:
            snapshot_data = await _latest_snapshot(v.id, db)
        if not viral_data:
            viral_data = await _latest_viral_score(v.id, db)
        if retention_data and snapshot_data and viral_data:
            break

    trend_data = await _channel_trend(channel_id, platform, db)

    recs = recommendation_engine.generate(
        channel_id=channel_id,
        platform=platform,
        retention=retention_data,
        snapshot=snapshot_data,
        viral=viral_data,
        trend=trend_data,
    )

    context = {
        "has_retention": retention_data is not None,
        "has_viral":     viral_data is not None,
        "has_trend":     trend_data is not None,
        "video_count":   len(videos),
    }
    session_id = await _persist_recs(recs, channel, platform, context, db)

    logger.info(
        "[Recommendations] channel=%s platform=%s session=%s recs=%d",
        channel_id, platform, session_id, len(recs),
    )

    return ChannelRecommendationsOut(
        channel_id=channel_id,
        platform=platform,
        session_id=session_id,
        generated_at=datetime.now(timezone.utc),
        total=len(recs),
        recommendations=[_rec_to_out(r) for r in recs[:limit]],
    )


# ── GET /recommendations/videos/{video_id} ───────────────────────────────────

@router.get("/videos/{video_id}", response_model=VideoRecommendationsOut)
async def video_recommendations(
    video_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Generate video-specific recommendations."""
    video = await _video_or_404(video_id, db)
    ch_r  = await db.execute(select(SocialChannel).where(SocialChannel.id == video.channel_id))
    channel  = ch_r.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    platform = _platform_str(channel)

    retention_data = await _latest_retention_analysis(video_id, db)
    snapshot_data  = await _latest_snapshot(video_id, db)
    viral_data     = await _latest_viral_score(video_id, db)

    recs = recommendation_engine.generate(
        channel_id=video.channel_id,
        platform=platform,
        retention=retention_data,
        snapshot=snapshot_data,
        viral=viral_data,
        video_id=video_id,
    )

    context = {"video_id": video_id, "title": video.title}
    session_id = await _persist_recs(recs, channel, platform, context, db)

    return VideoRecommendationsOut(
        video_id=video_id,
        channel_id=video.channel_id,
        platform=platform,
        session_id=session_id,
        generated_at=datetime.now(timezone.utc),
        total=len(recs),
        recommendations=[_rec_to_out(r) for r in recs],
    )


# ── GET /recommendations/channels/{channel_id}/hooks ─────────────────────────

@router.get("/channels/{channel_id}/hooks", response_model=HookRecommendationOut)
async def hook_recommendations(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Analyse hook performance history and recommend best hook styles."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    # Collect videos with early-retention data
    vids_r = await db.execute(
        select(SocialVideo).where(SocialVideo.channel_id == channel_id)
    )
    videos = list(vids_r.scalars().all())

    video_dicts: List[Dict[str, Any]] = []
    for v in videos:
        max_r = await db.execute(
            select(func.max(RetentionSnapshot.collected_at))
            .where(RetentionSnapshot.video_id == v.id)
        )
        max_ts = max_r.scalar()
        early_ret = None
        if max_ts:
            pts_r = await db.execute(
                select(RetentionSnapshot)
                .where(
                    RetentionSnapshot.video_id == v.id,
                    RetentionSnapshot.collected_at == max_ts,
                    RetentionSnapshot.timestamp_second <= 30,
                )
                .order_by(desc(RetentionSnapshot.timestamp_second))
                .limit(1)
            )
            pt = pts_r.scalar_one_or_none()
            if pt:
                early_ret = pt.retention_percentage
        video_dicts.append({
            "title":           v.title or "",
            "description":     v.description or "",
            "early_retention": early_ret,
        })

    result = hook_recommender.analyse(video_dicts, platform, channel_id)

    context = {"type": "hooks", "video_count": len(video_dicts)}
    session_id = await _persist_recs(result.recommendations, channel, platform, context, db)

    return HookRecommendationOut(
        channel_id=channel_id,
        platform=platform,
        top_hook_type=result.top_hook_type,
        avg_retention_delta=result.avg_retention_delta,
        recommendations=[_rec_to_out(r) for r in result.recommendations],
        hook_performance=[h.to_dict() for h in result.hook_performance],
        insights=result.insights,
    )


# ── GET /recommendations/channels/{channel_id}/posting-strategy ──────────────

@router.get("/channels/{channel_id}/posting-strategy", response_model=PostingStrategyOut)
async def posting_strategy_recommendations(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Analyse posting patterns and recommend optimal publishing windows."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    vids_r = await db.execute(
        select(SocialVideo).where(SocialVideo.channel_id == channel_id)
        .order_by(desc(SocialVideo.published_at))
    )
    videos = list(vids_r.scalars().all())

    video_dicts: List[Dict[str, Any]] = []
    for v in videos:
        snap = await _latest_snapshot(v.id, db)
        video_dicts.append({
            "published_at":   v.published_at,
            "engagement_rate": snap.get("engagement_rate", 0.0) if snap else 0.0,
            "views":           snap.get("views", 0) if snap else 0,
        })

    result = posting_strategy.analyse(video_dicts, platform, channel_id)

    context = {"type": "posting_strategy", "video_count": len(video_dicts)}
    session_id = await _persist_recs(result.recommendations, channel, platform, context, db)

    return PostingStrategyOut(
        channel_id=channel_id,
        platform=platform,
        best_days=result.best_days,
        best_hours=result.best_hours,
        posting_frequency=result.posting_frequency,
        consistency_score=result.consistency_score,
        recommendations=[_rec_to_out(r) for r in result.recommendations],
        insights=result.insights,
    )


# ── GET /recommendations/channels/{channel_id}/duration-advice ───────────────

@router.get("/channels/{channel_id}/duration-advice", response_model=DurationAdviceOut)
async def duration_advice(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Analyse duration patterns and recommend optimal video length."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    vids_r = await db.execute(
        select(SocialVideo).where(SocialVideo.channel_id == channel_id)
    )
    videos = list(vids_r.scalars().all())

    video_dicts: List[Dict[str, Any]] = []
    for v in videos:
        snap = await _latest_snapshot(v.id, db)
        video_dicts.append({
            "duration_seconds": v.duration_seconds or 0,
            "completion_rate":  snap.get("completion_rate", 0.0) if snap else 0.0,
            "engagement_rate":  snap.get("engagement_rate", 0.0) if snap else 0.0,
            "views":            snap.get("views", 0) if snap else 0,
        })

    result = duration_advisor.advise(video_dicts, platform, channel_id)

    context = {"type": "duration_advice", "video_count": len(video_dicts)}
    session_id = await _persist_recs(result.recommendations, channel, platform, context, db)

    return DurationAdviceOut(
        channel_id=channel_id,
        platform=platform,
        current_avg_duration=result.current_avg_duration,
        ideal_range=result.ideal_range,
        platform_ideal=result.platform_ideal,
        top_bucket=result.top_bucket,
        recommendations=[_rec_to_out(r) for r in result.recommendations],
        bucket_stats=result.bucket_stats,
        insights=result.insights,
    )


# ── GET /recommendations/channels/{channel_id}/cta-analysis ──────────────────

@router.get("/channels/{channel_id}/cta-analysis", response_model=CTAAnalysisOut)
async def cta_analysis(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Analyse CTA placement effectiveness across channel videos."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    vids_r = await db.execute(
        select(SocialVideo).where(SocialVideo.channel_id == channel_id)
    )
    videos = list(vids_r.scalars().all())

    curves: List[List[Dict]] = []
    completion_rates: List[float] = []

    for v in videos:
        max_r = await db.execute(
            select(func.max(RetentionSnapshot.collected_at))
            .where(RetentionSnapshot.video_id == v.id)
        )
        max_ts = max_r.scalar()
        if not max_ts:
            continue

        pts_r = await db.execute(
            select(RetentionSnapshot)
            .where(
                RetentionSnapshot.video_id == v.id,
                RetentionSnapshot.collected_at == max_ts,
            )
            .order_by(RetentionSnapshot.timestamp_second)
        )
        pts = list(pts_r.scalars().all())
        if pts:
            curves.append([
                {"timestamp_second": p.timestamp_second, "retention_percentage": p.retention_percentage}
                for p in pts
            ])
            completion_rates.append(pts[-1].retention_percentage)

    snap_agg_r = await db.execute(
        select(func.avg(AnalyticsSnapshot.completion_rate))
        .where(AnalyticsSnapshot.channel_id == channel_id)
    )
    avg_comp = float(snap_agg_r.scalar() or 0.0)

    # Use retention-curve completion if no snapshot data
    if avg_comp == 0 and completion_rates:
        avg_comp = sum(completion_rates) / len(completion_rates)

    result = cta_optimizer.analyse(curves, completion_rates, platform, channel_id)

    context = {"type": "cta_analysis", "curves_analysed": len(curves)}
    session_id = await _persist_recs(result.recommendations, channel, platform, context, db)

    return CTAAnalysisOut(
        channel_id=channel_id,
        platform=platform,
        avg_completion_rate=result.avg_completion_rate or avg_comp,
        late_exit_detected=result.late_exit_detected,
        suggested_cta_window=result.suggested_cta_window,
        recommendations=[_rec_to_out(r) for r in result.recommendations],
        insights=result.insights,
    )
