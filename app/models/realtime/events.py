"""
DB models for Phase 8 — Real-Time Cognitive Intelligence Layer.

Tables:
  realtime_events            — incoming analytics / trigger events
  cognitive_state_snapshots  — channel reasoning state at a point in time
  drift_signals              — rolling window performance drift detections
  strategic_alerts           — actionable alerts with cooldown/severity support
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
)
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


# ── RealtimeEvent ─────────────────────────────────────────────────────────────

class RealtimeEvent(Base):
    """
    Stores every event published to the event bus.
    Supports replay (processed flag) and history queries.
    """
    __tablename__ = "realtime_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    # e.g. analytics_update | drift_detected | alert_triggered | agent_reacted | manual
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)  # service name

    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    processed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_realtime_events_channel_type", "channel_id", "event_type"),
        Index("ix_realtime_events_channel_created", "channel_id", "created_at"),
    )


# ── CognitiveStateSnapshot ────────────────────────────────────────────────────

class CognitiveStateSnapshot(Base):
    """
    Periodic snapshot of the channel's cognitive/strategic reasoning state.
    Derived from consensus + drift + alerts; never triggers publishing.
    """
    __tablename__ = "cognitive_state_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    # Derived from strategy engine / consensus
    strategic_direction: Mapped[str] = mapped_column(
        String(32), nullable=False, default="maintain"
    )  # accelerate | maintain | stabilize | pivot

    urgency_level: Mapped[str] = mapped_column(
        String(16), nullable=False, default="low"
    )  # low | medium | high | critical

    active_priorities: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    dominant_hook: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Scores from latest agent consensus
    agent_agreement_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    consensus_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Compact summary of active drift signals
    drift_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    # How many realtime events were processed to build this state
    events_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_cognitive_snapshots_channel_created", "channel_id", "created_at"),
    )


# ── DriftSignal ───────────────────────────────────────────────────────────────

class DriftSignal(Base):
    """
    Statistically-detected performance drift in a rolling window.
    magnitude: −1 (strong decline) → +1 (strong improvement).
    confidence >= 0.60 required before alerting (safety threshold).
    """
    __tablename__ = "drift_signals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    drift_type: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )  # completion | engagement | hook_performance | pacing | viral_score

    magnitude: Mapped[float] = mapped_column(Float, nullable=False)   # −1 to +1
    confidence: Mapped[float] = mapped_column(Float, nullable=False)  # 0.0 to 1.0

    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    window_size: Mapped[int] = mapped_column(Integer, nullable=False, default=10)

    # False once superseded by newer signal of same type
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_drift_signals_channel_type_active", "channel_id", "drift_type", "is_active"),
    )


# ── StrategicAlert ────────────────────────────────────────────────────────────

class StrategicAlert(Base):
    """
    Human-facing alert requiring creator attention.
    Cooldown prevents alert spam; is_read tracks inbox state.
    """
    __tablename__ = "strategic_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    alert_type: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )  # retention_collapse | hook_fatigue | engagement_drop
      # trend_opportunity | experiment_waiting | platform_drift

    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default="info"
    )  # info | warning | critical

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")

    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    # No new alert of same type emitted until cooldown_until passes
    cooldown_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_strategic_alerts_channel_unread", "channel_id", "is_read"),
        Index("ix_strategic_alerts_channel_type", "channel_id", "alert_type"),
    )
