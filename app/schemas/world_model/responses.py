"""Pydantic schemas — Phase 18 World Modeling & Behavioral Simulation Layer."""
from __future__ import annotations
from pydantic import BaseModel, ConfigDict
from typing import Any


class _NsBase(BaseModel):
    model_config = ConfigDict(protected_namespaces=())


# ── Audience Behavior Simulation ─────────────────────────────────────────────

class AudienceSegmentSchema(BaseModel):
    segment_id: str
    name: str
    age_range: str
    engagement_affinity: float
    completion_rate_baseline: float
    viral_share_probability: float
    peak_activity_hours: list[int]
    content_preferences: list[str]


class DropOffPointSchema(BaseModel):
    second: int
    drop_pct: float


class AudienceSimulationSchema(BaseModel):
    simulation_id: str
    content_topic: str
    platform: str
    segments: list[AudienceSegmentSchema]
    predicted_completion_rate: float
    predicted_engagement_rate: float
    predicted_viral_coefficient: float
    drop_off_seconds: list[dict]
    optimal_content_length: int
    best_hook_style: str
    confidence: float
    source: str
    insights: list[str]


# ── Creator Ecosystem ─────────────────────────────────────────────────────────

class CreatorProfileSchema(BaseModel):
    creator_id: str
    archetype: str
    estimated_followers: int
    growth_rate_monthly: float
    niche_overlap: float
    threat_level: float
    collaboration_score: float


class CreatorEcosystemSchema(_NsBase):
    model_id: str
    niche: str
    platform: str
    saturation_score: float
    opportunity_score: float
    total_active_creators: int
    competitor_profiles: list[CreatorProfileSchema]
    growth_trajectory: str
    best_differentiation_angles: list[str]
    collaboration_opportunities: list[str]
    confidence: float
    source: str


# ── Trend Causality Map ───────────────────────────────────────────────────────

class CausalNodeSchema(BaseModel):
    node_id: str
    event: str
    event_type: str
    lead_time_days: int
    strength: float
    confidence: float


class TrendCausalityMapSchema(BaseModel):
    map_id: str
    topic: str
    platform: str
    trend_direction: str
    trend_velocity: float
    causal_chain: list[CausalNodeSchema]
    key_triggers: list[str]
    suppression_risks: list[str]
    optimal_entry_window_days: int
    confidence: float
    source: str


# ── Future State Simulation ───────────────────────────────────────────────────

class FutureScenarioSchema(BaseModel):
    scenario_id: str
    label: str
    horizon_days: int
    projected_followers: int
    projected_avg_views: int
    projected_revenue_usd: float
    viral_event_probability: float
    strategy_adjustments: list[str]
    risk_factors: list[str]
    probability_weight: float


class FutureStateSimulationSchema(BaseModel):
    simulation_id: str
    current_state: dict[str, Any]
    horizon_days: int
    scenarios: list[FutureScenarioSchema]
    recommended_scenario: str
    critical_decision_points: list[str]
    confidence: float
    source: str


# ── Psychological Engagement ──────────────────────────────────────────────────

class PsychologicalLeverSchema(BaseModel):
    lever_id: str
    name: str
    category: str
    activation_strength: float
    timing_seconds: int
    implementation: str


class PsychologicalEngagementSchema(_NsBase):
    model_id: str
    topic: str
    platform: str
    dominant_emotion: str
    emotional_arc: list[str]
    levers: list[PsychologicalLeverSchema]
    retention_score: float
    share_motivation_score: float
    comment_trigger_score: float
    psychological_hook: str
    confidence: float
    source: str


# ── Cross-Platform Forecast ───────────────────────────────────────────────────

class PlatformForecastSchema(BaseModel):
    platform: str
    expected_reach_multiplier: float
    algorithm_affinity: float
    audience_transfer_rate: float
    repurposing_effort: str
    priority_rank: int
    projected_growth_30d: str
    specific_optimizations: list[str]


class CrossPlatformForecastSchema(BaseModel):
    forecast_id: str
    primary_platform: str
    niche: str
    platform_forecasts: list[PlatformForecastSchema]
    recommended_expansion_order: list[str]
    cross_platform_synergies: list[str]
    total_addressable_reach: int
    expansion_readiness_score: float
    confidence: float
    source: str


# ── List response ─────────────────────────────────────────────────────────────

class WorldModelHistorySchema(BaseModel):
    audience_simulations: list[dict]
    creator_ecosystems: list[dict]
    trend_causality_maps: list[dict]
    future_state_simulations: list[dict]
    psychological_models: list[dict]
    cross_platform_forecasts: list[dict]
    total_records: int
