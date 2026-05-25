"""
Background analytics scheduler.
Runs a collection pass every ANALYTICS_INTERVAL_HOURS (default 6h).
Starts as an asyncio Task inside the FastAPI lifespan — no extra process needed.
"""
from __future__ import annotations
import asyncio
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

_INTERVAL_HOURS = float(os.getenv("ANALYTICS_INTERVAL_HOURS", "6"))
_task: Optional[asyncio.Task] = None


async def _run_loop() -> None:
    while True:
        try:
            await _collect_all()
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.exception("Analytics scheduler error: %s", exc)

        await asyncio.sleep(_INTERVAL_HOURS * 3600)


async def _collect_all() -> None:
    from app.database import AsyncSessionLocal
    from app.services.social.channel_service import list_channels
    from app.services.social.analytics_service import sync_channel_analytics

    async with AsyncSessionLocal() as db:
        channels = await list_channels(db)

    logger.info("Analytics scheduler: collecting for %d channels", len(channels))

    for channel in channels:
        try:
            async with AsyncSessionLocal() as db:
                result = await sync_channel_analytics(channel, db)
            logger.info(
                "Channel %s (%s): %d collected, %d errors",
                channel.name, channel.platform,
                result["collected"], result["errors"],
            )
        except Exception as exc:
            logger.warning("Failed analytics for channel %s: %s", channel.id, exc)


def start() -> None:
    global _task
    loop = asyncio.get_event_loop()
    _task = loop.create_task(_run_loop())
    logger.info("Analytics scheduler started (interval=%.1fh)", _INTERVAL_HOURS)


def stop() -> None:
    global _task
    if _task and not _task.done():
        _task.cancel()
        logger.info("Analytics scheduler stopped")
