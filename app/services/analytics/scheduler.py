"""
Analytics Collection Scheduler.

Runs a periodic background task that collects analytics for every
active channel across all platforms.

Config via .env:
  ANALYTICS_INTERVAL_HOURS=6   (default)

Start/stop are called from app/main.py lifespan context.
"""
from __future__ import annotations
import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

_task: Optional[asyncio.Task] = None


# ── Public API ────────────────────────────────────────────────────────────────

def start() -> None:
    """Schedule the collection loop. Safe to call multiple times."""
    global _task
    if _task and not _task.done():
        logger.warning("[Scheduler] Already running — skipping duplicate start")
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.error("[Scheduler] No running event loop — cannot start")
        return
    _task = loop.create_task(_run_loop(), name="analytics-scheduler")
    interval = float(os.getenv("ANALYTICS_INTERVAL_HOURS", "6"))
    logger.info("[Scheduler] Started | interval=%.1fh", interval)


def stop() -> None:
    """Cancel the collection loop gracefully."""
    global _task
    if _task and not _task.done():
        _task.cancel()
        logger.info("[Scheduler] Stopped")


# ── Collection loop ───────────────────────────────────────────────────────────

async def _run_loop() -> None:
    interval_hours   = float(os.getenv("ANALYTICS_INTERVAL_HOURS", "6"))
    interval_seconds = interval_hours * 3600

    # Initial delay — let the app finish booting before first collection
    await asyncio.sleep(30)

    while True:
        cycle_start = datetime.now(timezone.utc)
        logger.info("[Scheduler] Cycle started | %s", cycle_start.isoformat())
        try:
            total = await _collect_all()
            elapsed = (datetime.now(timezone.utc) - cycle_start).total_seconds()
            logger.info(
                "[Scheduler] Cycle complete | snapshots=%d elapsed=%.1fs next_in=%.0fs",
                total, elapsed, interval_seconds,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("[Scheduler] Cycle failed: %s", exc)

        await asyncio.sleep(interval_seconds)


async def _collect_all() -> int:
    """Collect analytics for all active channels. Returns total snapshots saved."""
    from app.database import AsyncSessionLocal
    from app.models.social.channel import SocialChannel, Platform
    from app.services.analytics import youtube_collector, tiktok_collector
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(SocialChannel).where(SocialChannel.is_active.is_(True))
        )
        channels = list(result.scalars().all())

    if not channels:
        logger.info("[Scheduler] No active channels to collect")
        return 0

    logger.info("[Scheduler] Collecting %d channel(s)", len(channels))

    total = 0
    for channel in channels:
        async with AsyncSessionLocal() as db:
            try:
                if channel.platform == Platform.youtube:
                    count = await youtube_collector.collect_channel(channel, db)
                elif channel.platform == Platform.tiktok:
                    count = await tiktok_collector.collect_channel(channel, db)
                else:
                    logger.warning("[Scheduler] Unknown platform=%s — skipping", channel.platform)
                    count = 0

                total += count
                logger.info(
                    "[Scheduler] Channel done | platform=%s channel=%s name=%r snapshots=%d",
                    channel.platform, channel.id, channel.name, count,
                )
            except Exception as exc:
                logger.error(
                    "[Scheduler] Channel failed | platform=%s channel=%s error=%s",
                    channel.platform, channel.id, exc,
                )

    return total
