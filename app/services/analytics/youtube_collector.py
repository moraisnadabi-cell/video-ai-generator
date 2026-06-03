"""
YouTube Analytics Collector.

Collects per-video metrics using:
  • YouTube Data API v3   — video metadata / likes / comments
  • YouTube Analytics API v2 — watch time / CTR / impressions / retention

One AnalyticsSnapshot row per video per collection cycle (never overwritten).
RetentionSnapshot rows stored when curve data is available.
"""
from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics.retention import RetentionSnapshot
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.social.channel import Platform, SocialChannel
from app.models.social.video import SocialVideo
from app.services.social.channel_service import ensure_valid_token
from app.integrations.youtube.analytics import YouTubeAnalyticsClient
from app.integrations.youtube.client import YouTubeClient
from app.services.analytics.metrics_processor import enrich

logger = logging.getLogger(__name__)

_MAX_RETRIES  = 3
_RETRY_DELAY  = 2.0   # seconds (multiplied by attempt number)
_INTER_VIDEO  = 0.5   # seconds between videos (rate-limit buffer)


# ── Public entry point ────────────────────────────────────────────────────────

async def collect_channel(channel: SocialChannel, db: AsyncSession) -> int:
    """Collect analytics for every video of a YouTube channel.
    Returns the number of snapshots saved."""
    logger.info(
        "[YouTube] Collection started | channel=%s name=%r",
        channel.id, channel.name,
    )

    try:
        token = await ensure_valid_token(channel, db)
    except Exception as exc:
        logger.error("[YouTube] Token refresh failed | channel=%s error=%s", channel.id, exc)
        return 0

    analytics_client = YouTubeAnalyticsClient(token)
    data_client = YouTubeClient(token)
    videos = await _load_videos(channel.id, db)

    if not videos:
        logger.info("[YouTube] No videos found | channel=%s", channel.id)
        return 0

    total = 0
    for video in videos:
        try:
            saved = await collect_video(video, channel, analytics_client, data_client, db)
            total += saved
        except Exception as exc:
            logger.error(
                "[YouTube] Video failed | video=%s error=%s",
                video.platform_video_id, exc,
            )
        await asyncio.sleep(_INTER_VIDEO)

    logger.info(
        "[YouTube] Collection finished | channel=%s snapshots=%d",
        channel.id, total,
    )
    return total


async def collect_video(
    video: SocialVideo,
    channel: SocialChannel,
    analytics_client: YouTubeAnalyticsClient,
    data_client: YouTubeClient,
    db: AsyncSession,
) -> int:
    """Collect and persist one video's analytics. Returns 1 on success, 0 on failure."""

    # ── Fetch Analytics API metrics with retry (watch time, CTR, retention) ───
    # A YouTube Analytics API costuma retornar vazio para canais pequenos —
    # tratamos {} como dado válido (não falha), pois as estatísticas públicas
    # vêm da Data API abaixo.
    raw: dict = {}
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            raw = await analytics_client.get_video_analytics(video.platform_video_id)
            break
        except Exception as exc:
            if attempt == _MAX_RETRIES:
                logger.error(
                    "[YouTube] Analytics API failed after %d attempts | video=%s error=%s",
                    _MAX_RETRIES, video.platform_video_id, exc,
                )
                break
            delay = _RETRY_DELAY * attempt
            logger.warning(
                "[YouTube] Attempt %d/%d failed | video=%s | retry in %.1fs | error=%s",
                attempt, _MAX_RETRIES, video.platform_video_id, delay, exc,
            )
            await asyncio.sleep(delay)

    # ── Estatísticas públicas via Data API (views/likes/comments confiáveis) ──
    stats: dict = {}
    try:
        stats = await data_client.get_video_statistics(video.platform_video_id)
    except Exception as exc:
        logger.warning(
            "[YouTube] Data API stats failed | video=%s error=%s",
            video.platform_video_id, exc,
        )

    # ── Build enriched metrics dict ───────────────────────────────────────────
    # views: prefere o total público (Data API); cai para a Analytics API
    metrics = enrich({
        "views":                 stats.get("views") if stats.get("views") is not None else raw.get("views", 0),
        "likes":                 stats.get("likes", 0),
        "comments":              stats.get("comments", 0),
        "shares":                stats.get("shares", 0),
        "watch_time":            raw.get("watch_time_hours", 0.0),
        "average_view_duration": raw.get("average_view_duration", 0.0),
        "completion_rate":       raw.get("average_view_percentage", 0.0),
        "impressions":           raw.get("impressions", 0),
        "ctr":                   raw.get("click_through_rate", 0.0),
    })

    now = datetime.now(timezone.utc)

    snapshot = AnalyticsSnapshot(
        platform=Platform.youtube,
        channel_id=channel.id,
        video_id=video.id,
        collected_at=now,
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

    # ── Retention curve ───────────────────────────────────────────────────────
    try:
        curve = await analytics_client.get_retention_curve(video.platform_video_id)
        if curve:
            duration = video.duration_seconds or 0
            for point in curve:
                position = float(point.get("position", 0))
                second   = int(position * duration) if duration else int(position * 100)
                db.add(RetentionSnapshot(
                    video_id=video.id,
                    collected_at=now,
                    timestamp_second=second,
                    retention_percentage=float(point.get("retention", 0)),
                ))
            logger.debug(
                "[YouTube] Retention curve stored | video=%s points=%d",
                video.platform_video_id, len(curve),
            )
    except Exception as exc:
        logger.warning(
            "[YouTube] Retention curve failed | video=%s error=%s",
            video.platform_video_id, exc,
        )

    await db.commit()
    logger.info(
        "[YouTube] Snapshot saved | video=%s views=%d ctr=%.2f%% engagement=%.2f%%",
        video.platform_video_id,
        metrics["views"],
        metrics["ctr"],
        metrics["engagement_rate"],
    )
    return 1


# ── Internal helpers ──────────────────────────────────────────────────────────

async def _load_videos(channel_id: str, db: AsyncSession) -> List[SocialVideo]:
    result = await db.execute(
        select(SocialVideo).where(SocialVideo.channel_id == channel_id)
    )
    return list(result.scalars().all())
