"""
Analytics collection: pull metrics from each platform and persist snapshots.
Each call creates a new VideoAnalytics row so historical trends are preserved.
"""
from __future__ import annotations
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.social.channel import Platform, SocialChannel
from app.models.social.video import SocialVideo
from app.models.social.analytics import VideoAnalytics
from app.integrations.youtube.client import YouTubeClient
from app.integrations.youtube.analytics import YouTubeAnalyticsClient
from app.integrations.tiktok.analytics import TikTokAnalyticsClient
from app.services.social.channel_service import ensure_valid_token

logger = logging.getLogger(__name__)


async def collect_video_analytics(
    video: SocialVideo, channel: SocialChannel, db: AsyncSession
) -> VideoAnalytics:
    access_token = await ensure_valid_token(channel, db)

    if channel.platform == Platform.youtube:
        stats = await YouTubeClient(access_token).get_video_statistics(video.platform_video_id)
        deep = await YouTubeAnalyticsClient(access_token).get_video_analytics(video.platform_video_id)
        retention = await YouTubeAnalyticsClient(access_token).get_retention_curve(video.platform_video_id)
        merged: Dict[str, Any] = {**stats, **deep}

    elif channel.platform == Platform.tiktok:
        tiktok = TikTokAnalyticsClient(access_token)
        merged = await tiktok.get_video_analytics(video.platform_video_id)
        retention = await tiktok.get_retention_curve(video.platform_video_id)

    else:
        raise ValueError(f"Unsupported platform: {channel.platform}")

    record = VideoAnalytics(
        video_id=video.id,
        views=int(merged.get("views", 0)),
        likes=int(merged.get("likes", 0)),
        comments=int(merged.get("comments", 0)),
        shares=int(merged.get("shares", 0)),
        watch_time_hours=float(merged.get("watch_time_hours", 0.0)),
        average_view_duration=float(merged.get("average_view_duration", 0.0)),
        average_view_percentage=float(merged.get("average_view_percentage", 0.0)),
        impressions=int(merged.get("impressions", 0)),
        click_through_rate=float(merged.get("click_through_rate", 0.0)),
        retention_curve=retention or None,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    logger.info(
        "Analytics collected for video %s — views=%d CTR=%.4f retention=%.1f%%",
        video.platform_video_id,
        record.views,
        record.click_through_rate,
        record.average_view_percentage,
    )
    return record


async def sync_channel_analytics(
    channel: SocialChannel, db: AsyncSession
) -> Dict[str, int]:
    """Collect analytics for every video in a channel. Returns summary counts."""
    result = await db.execute(select(SocialVideo).where(SocialVideo.channel_id == channel.id))
    videos = list(result.scalars().all())

    collected = errors = 0
    for video in videos:
        try:
            await collect_video_analytics(video, channel, db)
            collected += 1
        except Exception as exc:
            errors += 1
            logger.warning("Analytics error for video %s: %s", video.id, exc)

    logger.info(
        "Analytics sync for channel %s: %d ok / %d errors / %d total",
        channel.id, collected, errors, len(videos),
    )
    return {"collected": collected, "errors": errors, "total": len(videos)}


async def get_video_analytics_history(
    video_id: str, db: AsyncSession, limit: int = 30
) -> List[VideoAnalytics]:
    result = await db.execute(
        select(VideoAnalytics)
        .where(VideoAnalytics.video_id == video_id)
        .order_by(VideoAnalytics.collected_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_analytics_summary(
    video_id: str, db: AsyncSession
) -> Optional[Dict[str, Any]]:
    latest_r = await db.execute(
        select(VideoAnalytics)
        .where(VideoAnalytics.video_id == video_id)
        .order_by(VideoAnalytics.collected_at.desc())
        .limit(1)
    )
    latest = latest_r.scalar_one_or_none()
    if not latest:
        return None

    agg = await db.execute(
        select(
            func.count(VideoAnalytics.id),
            func.avg(VideoAnalytics.click_through_rate),
            func.avg(VideoAnalytics.average_view_percentage),
        ).where(VideoAnalytics.video_id == video_id)
    )
    count, avg_ctr, avg_retention = agg.one()

    return {
        "video_id": video_id,
        "total_views": latest.views,
        "total_likes": latest.likes,
        "avg_ctr": round(float(avg_ctr or 0), 4),
        "avg_retention": round(float(avg_retention or 0), 2),
        "latest_collected_at": latest.collected_at,
        "data_points": int(count),
    }
