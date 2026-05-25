"""
DB models for Phase 10 — Autonomous Strategic Planning Layer.

Tables:
  strategic_plans          — long-term strategic plans
  strategic_goals          — KPI goal sets with achievement probabilities
  campaign_plans           — coordinated content campaign plans
  opportunity_rankings     — prioritized opportunity lists
  growth_sequences         — ordered growth phase sequences
  strategic_memory_graphs  — relationship graphs between patterns/outcomes
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Index, Integer, String, Text
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class StrategicPlan(Base):
    __tablename__ = "strategic_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)

    # Serialized StrategicPlan fields
    initiatives: Mapped[dict] = mapped_column(JSON, nullable=False, default=list)
    risk_stance: Mapped[str] = mapped_column(String(32), nullable=False, default="balanced")
    overall_direction: Mapped[str] = mapped_column(String(32), nullable=False, default="maintain")
    anti_overoptimization: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)
    data_quality: Mapped[str] = mapped_column(String(32), nullable=False, default="insufficient")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_strategic_plans_channel_created", "channel_id", "created_at"),
    )


class StrategicGoalSet(Base):
    __tablename__ = "strategic_goals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)

    goals: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    goals_on_track: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    goals_at_risk: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    goals_off_track: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overall_achievement_probability: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_quality: Mapped[str] = mapped_column(String(32), nullable=False, default="insufficient")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_strategic_goals_channel_created", "channel_id", "created_at"),
    )


class CampaignPlanRecord(Base):
    __tablename__ = "campaign_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)

    campaigns: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    total_videos_planned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    diversity_index: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_quality: Mapped[str] = mapped_column(String(32), nullable=False, default="insufficient")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_campaign_plans_channel_created", "channel_id", "created_at"),
    )


class OpportunityRankingRecord(Base):
    __tablename__ = "opportunity_rankings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    opportunities: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    top_opportunity: Mapped[str | None] = mapped_column(String(64), nullable=True)
    highest_leverage_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    overall_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_quality: Mapped[str] = mapped_column(String(32), nullable=False, default="insufficient")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_opportunity_rankings_channel_created", "channel_id", "created_at"),
    )


class GrowthSequenceRecord(Base):
    __tablename__ = "growth_sequences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)

    steps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    active_phase: Mapped[str] = mapped_column(String(32), nullable=False, default="optimize")
    total_duration_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parallel_steps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    data_quality: Mapped[str] = mapped_column(String(32), nullable=False, default="insufficient")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_growth_sequences_channel_created", "channel_id", "created_at"),
    )


class StrategicMemoryGraphRecord(Base):
    __tablename__ = "strategic_memory_graphs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    nodes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    edges: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    dominant_pattern: Mapped[str | None] = mapped_column(String(64), nullable=True)
    conflict_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    amplification_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    graph_density: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_quality: Mapped[str] = mapped_column(String(32), nullable=False, default="insufficient")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_memory_graphs_channel_created", "channel_id", "created_at"),
    )
