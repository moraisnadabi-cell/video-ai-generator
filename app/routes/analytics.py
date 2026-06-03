"""
Analytics Collection Engine — API routes.

GET  /analytics/channels/{channel_id}/overview      channel aggregates + latest snapshot
GET  /analytics/videos/{video_id}/metrics           paginated snapshot history
GET  /analytics/videos/{video_id}/retention         latest (or specific) retention curve
POST /analytics/channels/{channel_id}/collect       trigger channel collection (background)
POST /analytics/videos/{video_id}/collect           trigger single-video collection (background)
"""
from __future__ import annotations
import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.analytics.retention import RetentionSnapshot
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.social.channel import SocialChannel
from app.models.social.video import SocialVideo
from app.schemas.analytics.snapshot import (
    ChannelOverviewOut,
    CollectTriggerOut,
    RetentionOut,
    RetentionPointOut,
    SnapshotOut,
    VideoMetricsOut,
)
from app.services.analytics.metrics_processor import retention_drop_rate, early_drop_rate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/analytics", tags=["Analytics Engine"])


# ── Helpers ───────────────────────────────────────────────────────────────────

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


# ── GET /analytics/channels/{channel_id}/overview ────────────────────────────

@router.get("/channels/{channel_id}/overview", response_model=ChannelOverviewOut)
async def channel_overview(channel_id: str, db: AsyncSession = Depends(get_db)):
    ch = await _channel_or_404(channel_id, db)

    count_r = await db.execute(
        select(func.count()).where(AnalyticsSnapshot.channel_id == channel_id)
    )
    total = count_r.scalar() or 0

    latest_r = await db.execute(
        select(AnalyticsSnapshot)
        .where(AnalyticsSnapshot.channel_id == channel_id)
        .order_by(desc(AnalyticsSnapshot.collected_at))
        .limit(1)
    )
    latest = latest_r.scalar_one_or_none()

    agg_r = await db.execute(
        select(
            func.sum(AnalyticsSnapshot.views).label("v"),
            func.sum(AnalyticsSnapshot.likes).label("l"),
            func.sum(AnalyticsSnapshot.comments).label("c"),
            func.sum(AnalyticsSnapshot.shares).label("s"),
            func.avg(AnalyticsSnapshot.ctr).label("avg_ctr"),
            func.avg(AnalyticsSnapshot.engagement_rate).label("avg_eng"),
            func.avg(AnalyticsSnapshot.completion_rate).label("avg_comp"),
        ).where(AnalyticsSnapshot.channel_id == channel_id)
    )
    row = agg_r.one()

    return ChannelOverviewOut(
        channel_id=channel_id,
        platform=ch.platform,
        total_snapshots=total,
        latest=SnapshotOut.model_validate(latest) if latest else None,
        totals={
            "views":    int(row.v or 0),
            "likes":    int(row.l or 0),
            "comments": int(row.c or 0),
            "shares":   int(row.s or 0),
        },
        averages={
            "ctr":        round(float(row.avg_ctr  or 0), 4),
            "engagement": round(float(row.avg_eng  or 0), 4),
            "completion": round(float(row.avg_comp or 0), 4),
        },
    )


# ── GET /analytics/videos/{video_id}/metrics ─────────────────────────────────

@router.get("/videos/{video_id}/metrics", response_model=VideoMetricsOut)
async def video_metrics(
    video_id: str,
    page:  int = Query(1,  ge=1),
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    await _video_or_404(video_id, db)

    offset = (page - 1) * limit
    snaps_r = await db.execute(
        select(AnalyticsSnapshot)
        .where(AnalyticsSnapshot.video_id == video_id)
        .order_by(desc(AnalyticsSnapshot.collected_at))
        .offset(offset)
        .limit(limit)
    )
    snapshots = list(snaps_r.scalars().all())

    count_r = await db.execute(
        select(func.count()).where(AnalyticsSnapshot.video_id == video_id)
    )
    total = count_r.scalar() or 0

    return VideoMetricsOut(
        video_id=video_id,
        snapshots=[SnapshotOut.model_validate(s) for s in snapshots],
        total=total,
        page=page,
        limit=limit,
    )


# ── GET /analytics/videos/{video_id}/retention ───────────────────────────────

@router.get("/videos/{video_id}/retention", response_model=RetentionOut)
async def video_retention(
    video_id: str,
    collected_at: Optional[str] = Query(None, description="ISO timestamp of a specific collection"),
    db: AsyncSession = Depends(get_db),
):
    await _video_or_404(video_id, db)

    query = select(RetentionSnapshot).where(RetentionSnapshot.video_id == video_id)

    if collected_at:
        from datetime import datetime as dt
        try:
            ts = dt.fromisoformat(collected_at)
            query = query.where(RetentionSnapshot.collected_at == ts)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid collected_at — use ISO 8601 format")
    else:
        max_r = await db.execute(
            select(func.max(RetentionSnapshot.collected_at))
            .where(RetentionSnapshot.video_id == video_id)
        )
        max_ts = max_r.scalar()
        if max_ts:
            query = query.where(RetentionSnapshot.collected_at == max_ts)

    result = await db.execute(query.order_by(RetentionSnapshot.timestamp_second))
    points = list(result.scalars().all())

    curve = [
        {"timestamp_second": p.timestamp_second, "retention_percentage": p.retention_percentage}
        for p in points
    ]

    return RetentionOut(
        video_id=video_id,
        collected_at=points[0].collected_at.isoformat() if points else None,
        points=[RetentionPointOut.model_validate(p) for p in points],
        drop_rate=retention_drop_rate(curve),
        early_drop=early_drop_rate(curve),
    )


# ── POST /analytics/channels/{channel_id}/collect ────────────────────────────

@router.post("/channels/{channel_id}/collect", status_code=202, response_model=CollectTriggerOut)
async def trigger_channel_collect(
    channel_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    ch = await _channel_or_404(channel_id, db)
    background_tasks.add_task(_bg_channel, channel_id)
    logger.info("[Analytics API] Channel collection triggered | channel=%s platform=%s", channel_id, ch.platform)
    return CollectTriggerOut(status="collection_started", channel_id=channel_id, platform=ch.platform)


# ── POST /analytics/videos/{video_id}/collect ────────────────────────────────

@router.post("/videos/{video_id}/collect", status_code=202, response_model=CollectTriggerOut)
async def trigger_video_collect(
    video_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    await _video_or_404(video_id, db)
    background_tasks.add_task(_bg_video, video_id)
    logger.info("[Analytics API] Video collection triggered | video=%s", video_id)
    return CollectTriggerOut(status="collection_started", video_id=video_id)


# ── Background tasks ──────────────────────────────────────────────────────────

async def _bg_channel(channel_id: str) -> None:
    from app.database import AsyncSessionLocal
    from app.models.social.channel import Platform
    from app.services.analytics import youtube_collector, tiktok_collector

    async with AsyncSessionLocal() as db:
        r = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
        channel = r.scalar_one_or_none()
        if not channel:
            return
        if channel.platform == Platform.youtube:
            await youtube_collector.collect_channel(channel, db)
        elif channel.platform == Platform.tiktok:
            await tiktok_collector.collect_channel(channel, db)


async def _bg_video(video_id: str) -> None:
    from app.database import AsyncSessionLocal
    from app.models.social.channel import Platform
    from app.services.analytics import youtube_collector, tiktok_collector
    from app.integrations.youtube.analytics import YouTubeAnalyticsClient
    from app.integrations.tiktok.client import TikTokClient
    from app.services.social.channel_service import ensure_valid_token

    async with AsyncSessionLocal() as db:
        v_r = await db.execute(select(SocialVideo).where(SocialVideo.id == video_id))
        video = v_r.scalar_one_or_none()
        if not video:
            return

        ch_r = await db.execute(select(SocialChannel).where(SocialChannel.id == video.channel_id))
        channel = ch_r.scalar_one_or_none()
        if not channel:
            return

        try:
            token = await ensure_valid_token(channel, db)
        except Exception as exc:
            logger.error("[Analytics API] Token refresh failed | channel=%s error=%s", channel.id, exc)
            return

        if channel.platform == Platform.youtube:
            from app.integrations.youtube.client import YouTubeClient
            client = YouTubeAnalyticsClient(token)
            data_client = YouTubeClient(token)
            await youtube_collector.collect_video(video, channel, client, data_client, db)
        elif channel.platform == Platform.tiktok:
            client = TikTokClient(token)
            await tiktok_collector.collect_video(video, channel, client, db)
