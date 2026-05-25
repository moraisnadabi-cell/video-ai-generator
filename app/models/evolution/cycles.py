"""
DB models for Phase 13 — Autonomous Evolution & Self-Improvement Layer.

Tables:
  evolution_cycles           — full evolution cycle run records
  optimization_reflections   — performance reflection snapshots
  consensus_calibrations     — consensus weight evolution records
  orchestration_mutations    — orchestration topology mutations
  infrastructure_fitness_scores — multi-dimensional fitness assessments
  evolutionary_strategies    — strategy generation evolution records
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


class EvolutionCycle(Base):
    __tablename__ = "evolution_cycles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    cycle_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    # Meta-optimizer results
    overall_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    efficiency_delta: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    weak_systems: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    strong_systems: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    mutations_blocked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Fitness
    overall_fitness: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    health_grade: Mapped[str] = mapped_column(String(2), nullable=False, default="C")

    # Strategy
    strategy_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    active_strategy_patterns: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    deprecated_patterns: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    # Applied mutations count
    applied_mutations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    suppressed_mutations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Calibration
    calibration_sensitivity: Mapped[str] = mapped_column(String(16), nullable=False, default="none")

    # Safety
    cooldown_applied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_evolution_cycles_channel_created", "channel_id", "created_at"),
    )


class OptimizationReflection(Base):
    __tablename__ = "optimization_reflections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    reflection_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    success_patterns: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    failure_patterns: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    recurring_mistakes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    learning_progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    diminishing_returns_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cycles_analyzed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    insights: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    strategic_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_optimization_reflections_channel_created", "channel_id", "created_at"),
    )


class ConsensusCalibration(Base):
    __tablename__ = "consensus_calibrations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evolution_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    current_weights: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    proposed_weights: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    calibrations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    conflict_reduction_estimate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    applied_calibrations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    suppressed_calibrations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uncertainty_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_consensus_calibrations_channel_created", "channel_id", "created_at"),
    )


class OrchestrationMutation(Base):
    __tablename__ = "orchestration_mutations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evolution_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    current_topology: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    proposed_topology: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    mutations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    total_efficiency_gain: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    applied_mutations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    suppressed_mutations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    topology_is_optimal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_orchestration_mutations_channel_created", "channel_id", "created_at"),
    )


class InfrastructureFitnessScore(Base):
    __tablename__ = "infrastructure_fitness_scores"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assessment_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    dimension_scores: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    overall_fitness: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    health_grade: Mapped[str] = mapped_column(String(2), nullable=False, default="C")
    weak_dimensions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    strong_dimensions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    recommendations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_infrastructure_fitness_channel_created", "channel_id", "created_at"),
    )


class EvolutionaryStrategyRecord(Base):
    __tablename__ = "evolutionary_strategies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    strategy_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    current_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    next_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    mutations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    superior_patterns: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    deprecated_patterns: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    active_patterns: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    fitness_improvement: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_evolutionary_strategies_channel_created", "channel_id", "created_at"),
    )
