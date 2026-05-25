"""
Alerting Engine — DB-accessing service.

Evaluates drift signals and channel state to produce StrategicAlert records.

Safety:
  - Cooldown windows prevent alert spam
  - Each alert_type has its own cooldown (defined in _COOLDOWNS_HOURS)
  - Confidence gate: only fires on signals with confidence >= 0.60
  - No content mutation or publishing triggered here
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.realtime.events import StrategicAlert
from app.services.realtime.drift_detector import DriftResult

logger = logging.getLogger(__name__)

_CONFIDENCE_THRESHOLD = 0.60

# Cooldown in hours per alert_type before the same type can fire again
_COOLDOWNS_HOURS: Dict[str, int] = {
    "retention_collapse":  6,
    "hook_fatigue":        12,
    "engagement_drop":     6,
    "trend_opportunity":   24,
    "experiment_waiting":  8,
    "platform_drift":      12,
}

_DEFAULT_COOLDOWN_HOURS = 8


async def _is_on_cooldown(
    channel_id: str,
    alert_type: str,
    db: AsyncSession,
) -> bool:
    now = datetime.now(timezone.utc)
    r = await db.execute(
        select(StrategicAlert)
        .where(
            StrategicAlert.channel_id == channel_id,
            StrategicAlert.alert_type == alert_type,
            StrategicAlert.cooldown_until > now,
        )
        .limit(1)
    )
    return r.scalar_one_or_none() is not None


async def _create_alert(
    channel_id: str,
    platform: str,
    alert_type: str,
    severity: str,
    title: str,
    description: str,
    db: AsyncSession,
) -> Optional[StrategicAlert]:
    """Create alert if not on cooldown. Returns the alert or None if suppressed."""
    if await _is_on_cooldown(channel_id, alert_type, db):
        logger.debug(
            "[AlertingEngine] suppressed (cooldown) channel=%s type=%s",
            channel_id, alert_type,
        )
        return None

    cooldown_hours = _COOLDOWNS_HOURS.get(alert_type, _DEFAULT_COOLDOWN_HOURS)
    cooldown_until = datetime.now(timezone.utc) + timedelta(hours=cooldown_hours)

    alert = StrategicAlert(
        channel_id=channel_id,
        platform=platform,
        alert_type=alert_type,
        severity=severity,
        title=title,
        description=description,
        cooldown_until=cooldown_until,
    )
    db.add(alert)
    logger.info(
        "[AlertingEngine] created alert channel=%s type=%s severity=%s",
        channel_id, alert_type, severity,
    )
    return alert


# ── Evaluators ────────────────────────────────────────────────────────────────

async def evaluate_drift_signals(
    channel_id: str,
    platform: str,
    drift_signals: List[DriftResult],
    db: AsyncSession,
) -> List[StrategicAlert]:
    """
    Convert significant drift signals into strategic alerts.
    Returns list of created alerts (may be empty if all on cooldown).
    """
    created: List[StrategicAlert] = []

    for signal in drift_signals:
        if not signal.is_significant:
            continue
        if signal.confidence < _CONFIDENCE_THRESHOLD:
            continue

        alert_type: Optional[str] = None
        severity = "info"
        title = ""
        description = signal.description

        if signal.drift_type == "completion" and signal.magnitude < -0.15:
            alert_type = "retention_collapse"
            severity   = "critical" if signal.magnitude < -0.30 else "warning"
            title      = f"Retention Declining ({abs(signal.magnitude)*100:.0f}% drop)"

        elif signal.drift_type == "engagement" and signal.magnitude < -0.15:
            alert_type = "engagement_drop"
            severity   = "critical" if signal.magnitude < -0.30 else "warning"
            title      = f"Engagement Dropping ({abs(signal.magnitude)*100:.0f}% drop)"

        elif signal.drift_type == "hook_performance" and signal.magnitude < -0.20:
            alert_type = "hook_fatigue"
            severity   = "warning"
            title      = "Hook Performance Declining — Consider Rotation"

        elif signal.drift_type == "viral_score" and signal.magnitude > 0.20:
            alert_type = "trend_opportunity"
            severity   = "info"
            title      = f"Positive Trend Detected (+{signal.magnitude*100:.0f}% viral score)"

        elif signal.drift_type == "pacing" and signal.magnitude < -0.20:
            alert_type = "platform_drift"
            severity   = "warning"
            title      = "Pacing Efficiency Declining"

        if alert_type:
            alert = await _create_alert(
                channel_id, platform, alert_type, severity, title, description, db
            )
            if alert:
                created.append(alert)

    return created


async def evaluate_experiment_waiting(
    channel_id: str,
    platform: str,
    active_experiments: List[Dict[str, Any]],
    db: AsyncSession,
) -> Optional[StrategicAlert]:
    """Fire an alert if experiments are waiting for human approval."""
    pending = [
        e for e in active_experiments
        if e.get("requires_approval") and not e.get("approved")
           and e.get("status") in ("created", "active")
    ]
    if not pending:
        return None

    return await _create_alert(
        channel_id=channel_id,
        platform=platform,
        alert_type="experiment_waiting",
        severity="info",
        title=f"{len(pending)} Experiment(s) Awaiting Your Approval",
        description=(
            f"{len(pending)} experiment(s) are ready but require creator approval "
            "before activation. Review in the Execution dashboard."
        ),
        db=db,
    )
