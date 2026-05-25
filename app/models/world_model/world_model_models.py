"""DB models — Phase 18 World Modeling & Behavioral Simulation Layer."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, JSON, DateTime, Text

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class AudienceSimulationRecord(Base):
    __tablename__ = "wm_audience_simulations"
    id                        = Column(Integer, primary_key=True, autoincrement=True)
    simulation_id             = Column(String(64), unique=True, index=True)
    content_topic             = Column(String(255), index=True)
    platform                  = Column(String(64), index=True)
    predicted_completion_rate = Column(Float)
    predicted_engagement_rate = Column(Float)
    predicted_viral_coeff     = Column(Float)
    optimal_content_length    = Column(Integer)
    best_hook_style           = Column(String(128))
    segments                  = Column(JSON)
    drop_off_seconds          = Column(JSON)
    insights                  = Column(JSON)
    confidence                = Column(Float)
    source                    = Column(String(32))
    created_at                = Column(DateTime(timezone=True), default=_now, index=True)


class CreatorEcosystemRecord(Base):
    __tablename__ = "wm_creator_ecosystems"
    id                          = Column(Integer, primary_key=True, autoincrement=True)
    model_id                    = Column(String(64), unique=True, index=True)
    niche                       = Column(String(255), index=True)
    platform                    = Column(String(64), index=True)
    saturation_score            = Column(Float)
    opportunity_score           = Column(Float)
    total_active_creators       = Column(Integer)
    growth_trajectory           = Column(String(32))
    competitor_profiles         = Column(JSON)
    best_differentiation_angles = Column(JSON)
    collaboration_opportunities = Column(JSON)
    confidence                  = Column(Float)
    source                      = Column(String(32))
    created_at                  = Column(DateTime(timezone=True), default=_now, index=True)


class TrendCausalityRecord(Base):
    __tablename__ = "wm_trend_causality_maps"
    id                           = Column(Integer, primary_key=True, autoincrement=True)
    map_id                       = Column(String(64), unique=True, index=True)
    topic                        = Column(String(255), index=True)
    platform                     = Column(String(64), index=True)
    trend_direction              = Column(String(32))
    trend_velocity               = Column(Float)
    causal_chain                 = Column(JSON)
    key_triggers                 = Column(JSON)
    suppression_risks            = Column(JSON)
    optimal_entry_window_days    = Column(Integer)
    confidence                   = Column(Float)
    source                       = Column(String(32))
    created_at                   = Column(DateTime(timezone=True), default=_now, index=True)


class FutureStateRecord(Base):
    __tablename__ = "wm_future_state_simulations"
    id                      = Column(Integer, primary_key=True, autoincrement=True)
    simulation_id           = Column(String(64), unique=True, index=True)
    current_state           = Column(JSON)
    horizon_days            = Column(Integer)
    scenarios               = Column(JSON)
    recommended_scenario    = Column(String(32))
    critical_decision_points = Column(JSON)
    confidence              = Column(Float)
    source                  = Column(String(32))
    created_at              = Column(DateTime(timezone=True), default=_now, index=True)


class PsychologicalModelRecord(Base):
    __tablename__ = "wm_psychological_models"
    id                     = Column(Integer, primary_key=True, autoincrement=True)
    model_id               = Column(String(64), unique=True, index=True)
    topic                  = Column(String(255), index=True)
    platform               = Column(String(64), index=True)
    content_style          = Column(String(64))
    dominant_emotion       = Column(String(64))
    emotional_arc          = Column(JSON)
    levers                 = Column(JSON)
    retention_score        = Column(Float)
    share_motivation_score = Column(Float)
    comment_trigger_score  = Column(Float)
    psychological_hook     = Column(Text)
    confidence             = Column(Float)
    source                 = Column(String(32))
    created_at             = Column(DateTime(timezone=True), default=_now, index=True)


class CrossPlatformForecastRecord(Base):
    __tablename__ = "wm_cross_platform_forecasts"
    id                           = Column(Integer, primary_key=True, autoincrement=True)
    forecast_id                  = Column(String(64), unique=True, index=True)
    primary_platform             = Column(String(64), index=True)
    niche                        = Column(String(255), index=True)
    platform_forecasts           = Column(JSON)
    recommended_expansion_order  = Column(JSON)
    cross_platform_synergies     = Column(JSON)
    total_addressable_reach      = Column(Integer)
    expansion_readiness_score    = Column(Float)
    confidence                   = Column(Float)
    source                       = Column(String(32))
    created_at                   = Column(DateTime(timezone=True), default=_now, index=True)
