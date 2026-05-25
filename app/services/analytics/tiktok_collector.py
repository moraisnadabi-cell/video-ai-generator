"""
TikTok Analytics Collector.

Collects per-video engagement metrics using TikTok API v2.

Deep metrics (watch_time, average_view_duration, completion_rate, CTR,
impressions) require TikTok Research API — fields default to 0 until
Research API access is granted and activated here.
"""
from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.social.channel import Platform, SocialChannel
from app.models.social.video import SocialVideo
from app.services.social.channel_service import ensure_valid_token
from app.integrations.tiktok.client import TikTokClient
from app.services.analytics.metrics_processor import enrich

logger = logging.getLogger(__name__)

_MAX_RETRIES = 3
_RETRY_DELAY = 2.0
_INTER_VIDEO = 0.5


# ── Public entry point ────────────────────────────────────────────────────────

async def collect_channel(channel: SocialChannel, db: AsyncSession) -> int:
    """Collect analytics for every TikTok video of a channel.
    Returns the number of snapshots saved."""
    logger.info(
        "[TikTok] Collection started | channel=%s name=%r",
        channel.id, channel.name,
    )

    try:
        token = await ensure_valid_token(channel, db)
    except Exception as exc:
        logger.error("[TikTok] Token refresh failed | channel=%s error=%s", channel.id, exc)
        return 0

    client = TikTokClient(token)
    videos = await _load_videos(channel.id, db)

    if not videos:
        logger.info("[TikTok] No videos found | channel=%s", channel.id)
        return 0

    total = 0
    for video in videos:
        try:
            saved = await collect_video(video, channel, client, db)
            total += saved
        except Exception as exc:
            logger.error(
                "[TikTok] Video failed | video=%s error=%s",
                video.platform_video_id, exc,
            )
        await asyncio.sleep(_INTER_VIDEO)

    logger.info(
        "[TikTok] Collection finished | channel=%s snapshots=%d",
        channel.id, total,
    )
    return total


async def collect_video(
    video: SocialVideo,
    channel: SocialChannel,
    client: TikTokClient,
    db: AsyncSession,
) -> int:
    """Collect and persist one TikTok video's analytics. Returns 1 on success, 0 on failure."""

    stats: dict = {}
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            stats = await client.get_video_statistics(video.platform_video_id)
            break
        except Exception as exc:
            if attempt == _MAX_RETRIES:
                logger.error(
                    "[TikTok] API failed after %d attempts | video=%s error=%s",
                    _MAX_RETRIES, video.platform_video_id, exc,
                )
                return 0
            delay = _RETRY_DELAY * attempt
            logger.warning(
                "[TikTok] Attempt %d/%d failed | video=%s | retry in %.1fs | error=%s",
                attempt, _MAX_RETRIES, video.platform_video_id, delay, exc,
            )
            await asyncio.sleep(delay)

    metrics = enrich({
        "views":    stats.get("views",    0),
        "likes":    stats.get("likes",    0),
        "comments": stats.get("comments", 0),
        "shares":   stats.get("shares",   0),
        # Research API fields — available after TikTok Research API approval
        "watch_time":            0.0,
        "average_view_duration": 0.0,
        "completion_rate":       0.0,
        "impressions":           0,
        "ctr":                   0.0,
    })

    snapshot = AnalyticsSnapshot(
        platform=Platform.tiktok,
        channel_id=channel.id,
        video_id=video.id,
        collected_at=datetime.now(timezone.utc),
        views=metrics["views"],
        likes=metrics["likes"],
        comments=metrics["comments"],
        shares=metrics["shares"],
        watch_time=metrics["watch_time"],
        average_view_duration=metrics["average_view_duration"],
        completion_rate=metrics["completion_rate"],
        impressions=metrics["impressions"],
        ctr=metrics["ctr"],
        engagement_rate=metrics["engagement_rate"],
    )
    db.add(snapshot)
    await db.commit()

    logger.info(
        "[TikTok] Snapshot saved | video=%s views=%d engagement=%.2f%%",
        video.platform_video_id,
        metrics["views"],
        metrics["engagement_rate"],
    )
    return 1


# ── Internal helpers ──────────────────────────────────────────────────────────

async def _load_videos(channel_id: str, db: AsyncSession) -> List[SocialVideo]:
    result = await db.execute(
        select(SocialVideo).where(SocialVideo.channel_id == channel_id)
    )
    return list(result.scalars().all())
