"""
DB models for Phase 12 — Cognitive Autonomous Coordination Layer.

Tables:
  cognitive_sessions        — orchestration session instances
  orchestration_decisions   — individual orchestration plan records
  agent_routes              — agent routing plans and outcomes
  attention_allocations     — attention scoring snapshots
  emergent_patterns         — detected cross-system emergent patterns
  meta_consensus_records    — hierarchical consensus resolution records
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class CognitiveSession(Base):
    __tablename__ = "cognitive_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    orchestration_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="balanced")
    active_layers: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    recursion_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overload_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    safety_gates: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    directive: Mapped[str] = mapped_column(String(32), nullable=False, default="maintain")
    overall_urgency: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    meta_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_cognitive_sessions_channel_created", "channel_id", "created_at"),
    )


class OrchestrationDecision(Base):
    __tablename__ = "orchestration_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    activations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    active_layers: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    skipped_layers: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    orchestration_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="balanced")
    recursion_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    has_conflicts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    safety_gates_triggered: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    estimated_total_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_orchestration_decisions_channel_created", "channel_id", "created_at"),
    )


class AgentRouteRecord(Base):
    __tablename__ = "agent_routes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    route_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    routes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    active_agents: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    deduped_agents: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    skipped_agents: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    parallel_groups: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    overall_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    urgency_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_agent_routes_channel_created", "channel_id", "created_at"),
    )


class AttentionAllocationRecord(Base):
    __tablename__ = "attention_allocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    focused_signals: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    suppressed_signals: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    attention_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.35)
    cognitive_load: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    top_signal_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    top_signal_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    noise_ratio: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_attention_allocations_channel_created", "channel_id", "created_at"),
    )


class EmergentPatternRecord(Base):
    __tablename__ = "emergent_patterns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    patterns: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    synergy_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflict_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    top_pattern_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    overall_coherence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    opportunity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_emergent_patterns_channel_created", "channel_id", "created_at"),
    )


class MetaConsensusRecord(Base):
    __tablename__ = "meta_consensus_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    directive: Mapped[str] = mapped_column(String(32), nullable=False, default="maintain")
    urgency: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    conflict_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dominant_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    uncertainty_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    inputs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    conflicts: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    adaptive_weights: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_meta_consensus_channel_created", "channel_id", "created_at"),
    )
