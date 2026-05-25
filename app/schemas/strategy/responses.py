"""
Pydantic response schemas for Phase 10 — Autonomous Strategic Planning Layer.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Strategic Plan schemas ────────────────────────────────────────────────────

class InitiativeOut(BaseModel):
    initiative_id: str
    title: str
    description: str
    horizon_days: int
    priority: str
    confidence: float
    expected_impact: str
    risk_level: str
    action_steps: List[str]
    success_metric: str


class StrategicPlanOut(BaseModel):
    channel_id: str
    platform: str
    horizon_days: int
    horizon_label: str
    initiatives: List[InitiativeOut]
    risk_stance: str
    overall_direction: str
    anti_overoptimization: bool
    critical_initiatives_count: int
    data_quality: str
    confidence: float
    explanation: str
    generated_at: datetime


# ── Goal schemas ──────────────────────────────────────────────────────────────

class StrategicGoalOut(BaseModel):
    goal_id: str
    goal_type: str
    title: str
    description: str
    target_value: float
    current_value: float
    unit: str
    horizon_days: int
    achievement_probability: float
    confidence: float
    progress_pct: float
    status: str
    kpi_metric: str
    explanation: str


class GoalSetOut(BaseModel):
    channel_id: str
    platform: str
    horizon_days: int
    goals: List[StrategicGoalOut]
    goals_on_track: int
    goals_at_risk: int
    goals_off_track: int
    overall_achievement_probability: float
    confidence: float
    data_quality: str
    explanation: str
    generated_at: datetime


# ── Campaign schemas ──────────────────────────────────────────────────────────

class CampaignVideoOut(BaseModel):
    sequence_position: int
    theme: str
    hook_style: str
    cta_type: str
    duration_target_seconds: int
    notes: str


class CampaignOut(BaseModel):
    campaign_id: str
    name: str
    theme: str
    objective: str
    platform: str
    video_count: int
    duration_days: int
    videos: List[CampaignVideoOut]
    hook_rotation_schedule: List[str]
    novelty_score: float
    expected_completion_boost: float
    confidence: float
    notes: str


class CampaignPlanOut(BaseModel):
    channel_id: str
    platform: str
    horizon_days: int
    campaigns: List[CampaignOut]
    total_videos_planned: int
    diversity_index: float
    confidence: float
    data_quality: str
    explanation: str
    generated_at: datetime


# ── Opportunity schemas ───────────────────────────────────────────────────────

class OpportunityOut(BaseModel):
    opportunity_id: str
    title: str
    category: str
    description: str
    leverage_score: float
    confidence: float
    effort_level: str
    time_to_impact_days: int
    risk_level: str
    signal_strength: str
    action: str
    why_now: str


class OpportunityRankingOut(BaseModel):
    channel_id: str
    platform: str
    opportunities: List[OpportunityOut]
    high_confidence: List[OpportunityOut]
    top_opportunity: Optional[str]
    highest_leverage_category: Optional[str]
    overall_confidence: float
    data_quality: str
    explanation: str
    generated_at: datetime


# ── Growth Sequence schemas ───────────────────────────────────────────────────

class SequenceStepOut(BaseModel):
    step_number: int
    phase: str
    action: str
    rationale: str
    dependencies: List[str]
    estimated_duration_days: int
    risk_level: str
    confidence: float
    blocking: bool


class GrowthSequenceOut(BaseModel):
    channel_id: str
    platform: str
    horizon_days: int
    steps: List[SequenceStepOut]
    active_phase: str
    total_duration_days: int
    parallel_steps: List[List[int]]
    confidence: float
    data_quality: str
    explanation: str
    generated_at: datetime


# ── Memory Graph schemas ──────────────────────────────────────────────────────

class GraphNodeOut(BaseModel):
    node_id: str
    node_type: str
    label: str
    attributes: Dict[str, Any]
    confidence: float
    frequency: int


class GraphEdgeOut(BaseModel):
    source_id: str
    target_id: str
    edge_type: str
    weight: float
    confidence: float
    evidence: str


class MemoryGraphOut(BaseModel):
    channel_id: str
    platform: str
    nodes: List[GraphNodeOut]
    edges: List[GraphEdgeOut]
    dominant_pattern: Optional[str]
    conflict_count: int
    amplification_count: int
    graph_density: float
    confidence: float
    data_quality: str
    explanation: str
    generated_at: datetime


# ── Strategy Consensus schema ─────────────────────────────────────────────────

class StrategyConsensusOut(BaseModel):
    channel_id: str
    platform: str
    horizon_days: int

    # Top-line signals
    overall_direction: str
    risk_stance: str
    active_phase: str
    top_opportunity: Optional[str]

    # Aggregated scores
    overall_plan_confidence: float
    overall_goal_probability: float
    strategy_urgency: str          # low | medium | high | critical

    # Component summaries
    initiatives_count: int
    goals_on_track: int
    goals_at_risk: int
    goals_off_track: int
    campaigns_planned: int
    sequence_steps: int
    graph_nodes: int
    graph_edges: int

    # Strategic recommendations
    top_recommendations: List[str]

    data_quality: str
    generated_at: datetime
