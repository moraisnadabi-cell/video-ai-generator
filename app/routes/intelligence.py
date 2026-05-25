"""
Viral Intelligence Engine — API routes.

GET  /intelligence/videos/{video_id}/viral-score
GET  /intelligence/videos/{video_id}/retention-analysis
GET  /intelligence/videos/{video_id}/patterns
GET  /intelligence/channels/{channel_id}/trends
GET  /intelligence/channels/{channel_id}/top-performing
GET  /intelligence/channels/{channel_id}/weakest-performing
"""
from __future__ import annotations
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.social.channel import SocialChannel
from app.models.social.video import SocialVideo
from app.schemas.intelligence.responses import (
    ChannelTrendOut,
    DropPointOut,
    FactorOut,
    MetricTrendOut,
    PatternOut,
    RetentionAnalysisOut,
    VideoRankOut,
    ViralScoreOut,
)
from app.services.intelligence import orchestrator

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/intelligence", tags=["Viral Intelligence"])


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _video_and_channel(video_id: str, db: AsyncSession):
    v_r = await db.execute(select(SocialVideo).where(SocialVideo.id == video_id))
    video = v_r.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    ch_r = await db.execute(select(SocialChannel).where(SocialChannel.id == video.channel_id))
    channel = ch_r.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    return video, channel


async def _channel_or_404(channel_id: str, db: AsyncSession) -> SocialChannel:
    r = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
    ch = r.scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    return ch


def _platform_str(channel: SocialChannel) -> str:
    p = channel.platform
    return p.value if hasattr(p, "value") else str(p)


# ── GET /intelligence/videos/{video_id}/viral-score ──────────────────────────

@router.get("/videos/{video_id}/viral-score", response_model=ViralScoreOut)
async def viral_score(video_id: str, db: AsyncSession = Depends(get_db)):
    """Compute and return the viral score for a video."""
    video, channel = await _video_and_channel(video_id, db)
    result = await orchestrator.compute_viral_score(video, channel, db)
    return ViralScoreOut(
        video_id=video.id,
        platform=_platform_str(channel),
        viral_score=result.viral_score,
        confidence=result.confidence,
        classification=result.classification,
        factors=[
            FactorOut(
                name=f.name,
                score=f.score,
                max_score=f.max_score,
                pct=f.pct,
                label=f.label,
                reason=f.reason,
            )
            for f in result.factors
        ],
        strongest_factors=result.strongest_factors,
        weakest_factors=result.weakest_factors,
        computed_at=result.computed_at.isoformat(),
    )


# ── GET /intelligence/videos/{video_id}/retention-analysis ───────────────────

@router.get("/videos/{video_id}/retention-analysis", response_model=RetentionAnalysisOut)
async def retention_analysis(video_id: str, db: AsyncSession = Depends(get_db)):
    """Analyze audience retention curve for a video."""
    video, _ = await _video_and_channel(video_id, db)
    result = await orchestrator.analyze_retention(video, db)
    return RetentionAnalysisOut(
        video_id=video.id,
        hook_retention=result.hook_retention,
        early_retention=result.early_retention,
        mid_retention=result.mid_retention,
        completion_rate=result.completion_rate,
        slope=result.slope,
        avg_drop_rate=result.avg_drop_rate,
        drop_points=[
            DropPointOut(
                timestamp_second=dp.timestamp_second,
                retention_before=dp.retention_before,
                retention_after=dp.retention_after,
                drop_magnitude=dp.drop_magnitude,
                severity=dp.severity,
                label=dp.label,
            )
            for dp in result.drop_points
        ],
        classification=result.classification,
        insights=result.insights,
    )


# ── GET /intelligence/videos/{video_id}/patterns ─────────────────────────────

@router.get("/videos/{video_id}/patterns", response_model=List[PatternOut])
async def video_patterns(video_id: str, db: AsyncSession = Depends(get_db)):
    """Detect and return performance patterns for a video."""
    video, channel = await _video_and_channel(video_id, db)
    patterns = await orchestrator.detect_patterns(video, channel, db)
    return [
        PatternOut(
            id=p.id,
            pattern_type=p.pattern_type,
            pattern_label=p.pattern_label,
            severity=p.severity,
            confidence=p.confidence,
            timestamp_second=p.timestamp_second,
            metrics=p.metrics,
            detected_at=p.detected_at,
        )
        for p in patterns
    ]


# ── GET /intelligence/channels/{channel_id}/trends ───────────────────────────

@router.get("/channels/{channel_id}/trends", response_model=ChannelTrendOut)
async def channel_trends(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Detect growth/decline trends for a channel over time."""
    channel = await _channel_or_404(channel_id, db)
    result = await orchestrator.analyze_channel_trends(channel, db)
    return ChannelTrendOut(
        channel_id=channel.id,
        platform=_platform_str(channel),
        snapshot_count=result.snapshot_count,
        time_span_days=result.time_span_days,
        overall=result.overall,
        metric_trends=[
            MetricTrendOut(
                metric=t.metric,
                slope=t.slope,
                direction=t.direction,
                first_value=t.first_value,
                last_value=t.last_value,
                change_pct=t.change_pct,
                r_squared=t.r_squared,
                confidence=t.confidence,
            )
            for t in result.metric_trends
        ],
        insights=result.insights,
    )


# ── GET /intelligence/channels/{channel_id}/top-performing ───────────────────

@router.get("/channels/{channel_id}/top-performing", response_model=List[VideoRankOut])
async def top_performing(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Return top 10 videos ranked by viral score (highest first)."""
    channel = await _channel_or_404(channel_id, db)
    ranked = await orchestrator.get_video_rankings(channel, db, limit=10, order="desc")
    return [VideoRankOut(**r) for r in ranked]


# ── GET /intelligence/channels/{channel_id}/weakest-performing ───────────────

@router.get("/channels/{channel_id}/weakest-performing", response_model=List[VideoRankOut])
async def weakest_performing(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Return 10 lowest-scoring videos by viral score."""
    channel = await _channel_or_404(channel_id, db)
    ranked = await orchestrator.get_video_rankings(channel, db, limit=10, order="asc")
    return [VideoRankOut(**r) for r in ranked]
