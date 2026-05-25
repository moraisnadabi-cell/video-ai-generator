"""
Pydantic response schemas for Phase 9 — Predictive Intelligence & Simulation Layer.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Forecast schemas ──────────────────────────────────────────────────────────

class MetricForecastOut(BaseModel):
    metric: str
    current_value: float
    forecast_values: List[float]
    lower_bound: List[float]
    upper_bound: List[float]
    confidence: float
    trend: str
    explanation: str


class PerformanceForecastOut(BaseModel):
    channel_id: str
    platform: str
    horizon_videos: int
    forecasts: List[MetricForecastOut]
    viral_probability: float
    viral_confidence: float
    growth_velocity: str
    overall_confidence: float
    data_quality: str
    explanation: str
    generated_at: datetime


# ── Simulation schemas ────────────────────────────────────────────────────────

class ScenarioResultOut(BaseModel):
    scenario: str
    label: str
    projected_completion_rate: float
    projected_engagement_rate: float
    projected_viral_score: float
    projected_retention_risk: float
    composite_score: float
    delta_vs_baseline: float
    confidence: float
    recommendation: str
    tradeoffs: List[str]


class SimulationResultOut(BaseModel):
    channel_id: str
    platform: str
    baseline_composite: float
    scenarios: List[ScenarioResultOut]
    best_scenario: Optional[str]
    overall_confidence: float
    explanation: str
    generated_at: datetime


class SimulateRequest(BaseModel):
    scenarios: Optional[List[str]] = None  # None = run all defaults


# ── Audience prediction schemas ───────────────────────────────────────────────

class AudienceSignalOut(BaseModel):
    signal_type: str
    direction: str
    magnitude: float
    confidence: float
    description: str


class AudiencePredictionOut(BaseModel):
    channel_id: str
    platform: str
    signals: List[AudienceSignalOut]
    significant_signals: List[AudienceSignalOut]
    predicted_retention_trend: str
    predicted_fatigue_level: str
    predicted_engagement_regime: str
    overall_risk: str
    confidence: float
    data_quality: str
    explanation: str
    generated_at: datetime


# ── Saturation schemas ────────────────────────────────────────────────────────

class SaturationSignalOut(BaseModel):
    signal_type: str
    severity: str
    confidence: float
    affected_metric: str
    description: str
    recommended_action: str


class SaturationReportOut(BaseModel):
    channel_id: str
    platform: str
    signals: List[SaturationSignalOut]
    overall_saturation_level: str
    platform_tolerance: float
    confidence: float
    data_quality: str
    hook_diversity_score: float
    rotation_recommended: bool
    explanation: str
    generated_at: datetime


# ── Trend forecast schemas ────────────────────────────────────────────────────

class TrendSignalOut(BaseModel):
    signal_type: str
    metric: str
    momentum: float
    momentum_confidence: float
    estimated_videos_remaining: Optional[int]
    opportunity_window: str
    description: str


class TrendForecastOut(BaseModel):
    channel_id: str
    platform: str
    signals: List[TrendSignalOut]
    active_signals: List[TrendSignalOut]
    dominant_trend_state: str
    best_opportunity: Optional[str]
    overall_confidence: float
    data_quality: str
    explanation: str
    generated_at: datetime


# ── Risk schemas ──────────────────────────────────────────────────────────────

class RiskFactorOut(BaseModel):
    risk_type: str
    severity: str
    probability: float
    confidence: float
    description: str
    mitigation: str


class RiskAssessmentOut(BaseModel):
    channel_id: str
    platform: str
    risk_factors: List[RiskFactorOut]
    critical_risks: List[RiskFactorOut]
    overall_risk_level: str
    collapse_probability: float
    churn_probability: float
    instability_score: float
    confidence: float
    data_quality: str
    immediate_actions: List[str]
    explanation: str
    generated_at: datetime


# ── Scenario model schemas ────────────────────────────────────────────────────

class ScenarioBranchOut(BaseModel):
    name: str
    label: str
    horizon_videos: int
    projected_viral_score: float
    projected_completion_rate: float
    projected_engagement_rate: float
    growth_multiplier: float
    confidence: float
    key_assumptions: List[str]
    risks: List[str]
    strategic_score: float


class ScenarioModelOut(BaseModel):
    channel_id: str
    platform: str
    branches: List[ScenarioBranchOut]
    recommended_branch: Optional[str]
    scaling_potential: str
    diversification_score: float
    overall_confidence: float
    data_quality: str
    explanation: str
    generated_at: datetime


# ── Predictive consensus schemas ──────────────────────────────────────────────

class PredictiveConsensusOut(BaseModel):
    channel_id: str
    platform: str
    strategic_direction: str
    urgency_level: str
    consensus_confidence: float
    predictive_urgency: str          # immediate | near_term | long_term | none
    forecast_adjusted_priorities: List[str]
    risk_weighted_recommendations: List[str]
    forecast_confidence: float
    risk_level: str
    generated_at: datetime
