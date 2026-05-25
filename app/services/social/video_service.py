"""
Video sync: pull the latest videos from each platform and persist them.
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.social.channel import Platform, SocialChannel
from app.models.social.video import SocialVideo
from app.integrations.youtube.client import YouTubeClient
from app.integrations.tiktok.client import TikTokClient
from app.services.social.channel_service import ensure_valid_token

logger = logging.getLogger(__name__)


def _parse_duration(raw) -> Optional[int]:
    """Convert ISO 8601 duration (PT1M30S) or seconds (int) to total seconds."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return int(raw)
    if isinstance(raw, str) and raw.startswith("PT"):
        try:
            import re
            h = int((re.search(r"(\d+)H", raw) or type("", (), {"group": lambda *_: 0})()).group(1) or 0)
            m = int((re.search(r"(\d+)M", raw) or type("", (), {"group": lambda *_: 0})()).group(1) or 0)
            s = int((re.search(r"(\d+)S", raw) or type("", (), {"group": lambda *_: 0})()).group(1) or 0)
            return h * 3600 + m * 60 + s
        except Exception:
            return None
    return None


def _parse_published_at(raw) -> Optional[datetime]:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=timezone.utc) if raw.tzinfo is None else raw
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(float(raw), tz=timezone.utc)
    if isinstance(raw, str):
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


async def sync_videos(channel: SocialChannel, db: AsyncSession) -> List[SocialVideo]:
    access_token = await ensure_valid_token(channel, db)

    if channel.platform == Platform.youtube:
        raw_videos = await YouTubeClient(access_token).list_videos(channel.platform_channel_id)
    elif channel.platform == Platform.tiktok:
        raw_videos = await TikTokClient(access_token).list_videos()
    else:
        raise ValueError(f"Unsupported platform: {channel.platform}")

    synced: List[SocialVideo] = []
    now = datetime.now(timezone.utc)

    for v in raw_videos:
        existing = await db.execute(
            select(SocialVideo).where(
                SocialVideo.channel_id == channel.id,
                SocialVideo.platform_video_id == v["platform_video_id"],
            )
        )
        video = existing.scalar_one_or_none()

        if video:
            video.title = v.get("title", video.title)
            video.thumbnail_url = v.get("thumbnail_url", video.thumbnail_url)
            video.last_synced_at = now
        else:
            video = SocialVideo(
                channel_id=channel.id,
                platform_video_id=v["platform_video_id"],
                title=v.get("title"),
                description=v.get("description"),
                thumbnail_url=v.get("thumbnail_url"),
                published_at=_parse_published_at(v.get("published_at")),
                duration_seconds=_parse_duration(v.get("duration")),
                last_synced_at=now,
            )
            db.add(video)

        synced.append(video)

    await db.commit()
    logger.info("Synced %d videos for channel %s (%s)", len(synced), channel.name, channel.platform)
    return synced


async def list_videos(channel_id: str, db: AsyncSession) -> List[SocialVideo]:
    result = await db.execute(
        select(SocialVideo)
        .where(SocialVideo.channel_id == channel_id)
        .order_by(SocialVideo.published_at.desc())
    )
    return list(result.scalars().all())


async def get_video(video_id: str, db: AsyncSession) -> Optional[SocialVideo]:
    result = await db.execute(select(SocialVideo).where(SocialVideo.id == video_id))
    return result.scalar_one_or_none()
