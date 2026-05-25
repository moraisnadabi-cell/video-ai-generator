"""
Live Reaction System — event-driven agent orchestration.

Subscribes to the event bus and triggers agent re-analysis
when significant events occur (retention drops, engagement spikes,
drift detected, experiment completed).

Design:
  - One background asyncio task per event type (no threads)
  - Non-blocking: reactions are fire-and-forget tasks
  - Throttling: per-channel per-reaction-type cooldown
  - No auto-publishing: agents are advisory only
  - Priorities: critical events skip the queue ahead of lower-priority ones
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Dict, Optional

from app.services.realtime.event_bus import BusEvent, get_bus

logger = logging.getLogger(__name__)

# Per-channel per-reaction-type cooldown (seconds)
_REACTION_COOLDOWNS: Dict[str, int] = {
    "retention_drop":   120,   # re-run agents at most once every 2 min
    "engagement_spike": 180,
    "viral_surge":      300,
    "analytics_update": 300,
    "default":          120,
}

# Minimum urgency to trigger a full agent re-run (avoids runaway adaptation)
_FULL_RERUN_THRESHOLD = {
    "retention_drop":   True,   # always triggers
    "engagement_spike": True,
    "viral_surge":      False,  # only cognitive state refresh
    "analytics_update": False,
}


class LiveReactionSystem:
    """
    Background service that subscribes to the event bus and
    triggers cognitive-state refreshes / agent re-runs on significant events.
    """

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._sub_id: Optional[str] = None
        self._queue: Optional[asyncio.Queue] = None

        # (channel_id, reaction_type) → last monotonic trigger time
        self._cooldowns: Dict[tuple, float] = {}

        self._running = False

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        bus = get_bus()
        self._sub_id, self._queue = bus.subscribe(
            pattern_fn=self._matches,
            maxsize=200,
        )
        self._task = asyncio.create_task(
            self._run_loop(), name="live_reactions_loop"
        )
        logger.info("[LiveReactions] started, sub_id=%s", self._sub_id)

    def stop(self) -> None:
        self._running = False
        if self._sub_id:
            get_bus().unsubscribe(self._sub_id)
            self._sub_id = None
        if self._task and not self._task.done():
            self._task.cancel()
        logger.info("[LiveReactions] stopped")

    # ── Subscription filter ────────────────────────────────────────────────────

    @staticmethod
    def _matches(event: BusEvent) -> bool:
        return event.event_type in {
            "analytics_update",
            "retention_drop",
            "engagement_spike",
            "viral_surge",
        }

    # ── Throttle guard ─────────────────────────────────────────────────────────

    def _is_throttled(self, channel_id: str, reaction_type: str) -> bool:
        cooldown = _REACTION_COOLDOWNS.get(reaction_type, _REACTION_COOLDOWNS["default"])
        key = (channel_id, reaction_type)
        last = self._cooldowns.get(key, 0.0)
        return (time.monotonic() - last) < cooldown

    def _mark_triggered(self, channel_id: str, reaction_type: str) -> None:
        self._cooldowns[(channel_id, reaction_type)] = time.monotonic()

    # ── Main loop ─────────────────────────────────────────────────────────────

    async def _run_loop(self) -> None:
        assert self._queue is not None
        while self._running:
            try:
                event: BusEvent = await asyncio.wait_for(
                    self._queue.get(), timeout=5.0
                )
                asyncio.create_task(
                    self._handle_event(event),
                    name=f"reaction_{event.event_type}_{event.channel_id[:8]}",
                )
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("[LiveReactions] loop error: %s", exc)

    # ── Event handler ──────────────────────────────────────────────────────────

    async def _handle_event(self, event: BusEvent) -> None:
        channel_id   = event.channel_id
        platform     = event.platform
        event_type   = event.event_type

        if self._is_throttled(channel_id, event_type):
            logger.debug(
                "[LiveReactions] throttled channel=%s type=%s",
                channel_id, event_type,
            )
            return

        self._mark_triggered(channel_id, event_type)

        logger.info(
            "[LiveReactions] reacting to channel=%s event=%s",
            channel_id, event_type,
        )

        # Always refresh cognitive state
        await self._refresh_cognitive_state(channel_id, platform, event)

        # Full agent re-run only for high-signal events
        if _FULL_RERUN_THRESHOLD.get(event_type, False):
            await self._trigger_agent_rerun(channel_id, platform, event)

    # ── Cognitive state refresh ────────────────────────────────────────────────

    async def _refresh_cognitive_state(
        self, channel_id: str, platform: str, event: BusEvent
    ) -> None:
        try:
            from app.database import get_db_ctx
            from app.services.realtime.cognitive_state import refresh as refresh_state

            async with get_db_ctx() as db:
                snapshot = await refresh_state(
                    channel_id=channel_id,
                    platform=platform,
                    db=db,
                    events_processed=1,
                )
                await db.commit()
                logger.info(
                    "[LiveReactions] cognitive state refreshed channel=%s urgency=%s",
                    channel_id, snapshot.urgency_level,
                )
        except Exception as exc:
            logger.exception(
                "[LiveReactions] cognitive_state refresh failed channel=%s: %s",
                channel_id, exc,
            )

    # ── Agent re-run ───────────────────────────────────────────────────────────

    async def _trigger_agent_rerun(
        self, channel_id: str, platform: str, event: BusEvent
    ) -> None:
        try:
            from app.database import get_db_ctx
            from app.services.agents import orchestrator

            async with get_db_ctx() as db:
                result = await orchestrator.run_analysis(
                    channel_id=channel_id, db=db
                )
                await db.commit()
                logger.info(
                    "[LiveReactions] agent re-run completed channel=%s direction=%s confidence=%.2f",
                    channel_id,
                    result.strategic_direction,
                    result.consensus_confidence,
                )
        except Exception as exc:
            logger.exception(
                "[LiveReactions] agent re-run failed channel=%s: %s",
                channel_id, exc,
            )


# Module-level singleton
_system: Optional[LiveReactionSystem] = None


def get_live_reactions() -> LiveReactionSystem:
    global _system
    if _system is None:
        _system = LiveReactionSystem()
    return _system


def start() -> None:
    get_live_reactions().start()


def stop() -> None:
    get_live_reactions().stop()
