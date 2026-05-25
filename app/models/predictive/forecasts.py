"""
DB models for Phase 9 — Predictive Intelligence & Simulation Layer.

Tables:
  predictive_forecasts      — performance metric forecasts
  strategy_simulations      — scenario simulation results
  audience_predictions      — audience behavior predictions
  saturation_predictions    — hook/strategy saturation reports
  trend_forecasts           — trend momentum forecasts
  risk_assessments          — performance risk evaluations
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


# ── PredictiveForecast ────────────────────────────────────────────────────────

class PredictiveForecast(Base):
    """Serialized PerformanceForecast result."""
    __tablename__ = "predictive_forecasts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    horizon_videos: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    data_quality: Mapped[str] = mapped_column(String(20), nullable=False, default="insufficient")

    # Serialized MetricForecast list
    forecasts_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    viral_probability: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    viral_confidence:  Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    growth_velocity:   Mapped[str]   = mapped_column(String(32), nullable=False, default="unknown")
    overall_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Expires after this many minutes — stale forecasts are not served
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_pred_forecasts_channel_created", "channel_id", "created_at"),
    )


# ── StrategySimulation ────────────────────────────────────────────────────────

class StrategySimulation(Base):
    """Serialized SimulationResult."""
    __tablename__ = "strategy_simulations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    baseline_composite: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    best_scenario:      Mapped[str | None] = mapped_column(String(64), nullable=True)
    overall_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Full simulation JSON (all scenarios)
    simulation_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_strat_sim_channel_created", "channel_id", "created_at"),
    )


# ── AudiencePrediction ────────────────────────────────────────────────────────

class AudiencePredictionRecord(Base):
    """Serialized AudiencePrediction."""
    __tablename__ = "audience_predictions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    predicted_retention_trend:    Mapped[str] = mapped_column(String(20), nullable=False, default="stable")
    predicted_fatigue_level:      Mapped[str] = mapped_column(String(20), nullable=False, default="low")
    predicted_engagement_regime:  Mapped[str] = mapped_column(String(20), nullable=False, default="stable")
    overall_risk:                 Mapped[str] = mapped_column(String(20), nullable=False, default="low")
    confidence:                   Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_quality:                 Mapped[str] = mapped_column(String(20), nullable=False, default="insufficient")

    signals_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_audience_pred_channel_created", "channel_id", "created_at"),
    )


# ── SaturationPrediction ──────────────────────────────────────────────────────

class SaturationPredictionRecord(Base):
    """Serialized SaturationReport."""
    __tablename__ = "saturation_predictions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    overall_saturation_level: Mapped[str]   = mapped_column(String(20), nullable=False, default="none")
    hook_diversity_score:     Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rotation_recommended:     Mapped[bool]  = mapped_column(Boolean, nullable=False, default=False)
    confidence:               Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_quality:             Mapped[str]   = mapped_column(String(20), nullable=False, default="insufficient")

    signals_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_saturation_pred_channel_created", "channel_id", "created_at"),
    )


# ── TrendForecastRecord ───────────────────────────────────────────────────────

class TrendForecastRecord(Base):
    """Serialized TrendForecast."""
    __tablename__ = "trend_forecasts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    dominant_trend_state: Mapped[str]        = mapped_column(String(20), nullable=False, default="unknown")
    best_opportunity:     Mapped[str | None] = mapped_column(String(64), nullable=True)
    overall_confidence:   Mapped[float]      = mapped_column(Float, nullable=False, default=0.0)
    data_quality:         Mapped[str]        = mapped_column(String(20), nullable=False, default="insufficient")

    signals_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_trend_forecast_channel_created", "channel_id", "created_at"),
    )


# ── RiskAssessmentRecord ──────────────────────────────────────────────────────

class RiskAssessmentRecord(Base):
    """Serialized RiskAssessment."""
    __tablename__ = "risk_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    channel_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    overall_risk_level:    Mapped[str]   = mapped_column(String(20), nullable=False, default="low")
    collapse_probability:  Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    churn_probability:     Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    instability_score:     Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confidence:            Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_quality:          Mapped[str]   = mapped_column(String(20), nullable=False, default="insufficient")

    risk_factors_json:     Mapped[dict]  = mapped_column(JSON, nullable=False, default=dict)
    immediate_actions:     Mapped[list]  = mapped_column(JSON, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    __table_args__ = (
        Index("ix_risk_assess_channel_created", "channel_id", "created_at"),
    )
