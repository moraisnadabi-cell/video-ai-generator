from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Strategy ──────────────────────────────────────────────────────────────────

class GrowthOpportunityOut(BaseModel):
    type:        str
    title:       str
    description: str
    impact:      str   # high | medium | low
    confidence:  float


class StrategyReportOut(BaseModel):
    channel_id:           str
    platform:             str
    overall_health:       str      # strong | growing | stable | at_risk | declining
    health_score:         float    # 0–100
    winning_formats:      List[str]
    declining_formats:    List[str]
    strategic_priorities: List[str]
    growth_opportunities: List[GrowthOpportunityOut]
    content_risks:        List[Dict[str, Any]]
    confidence:           float
    analysis_period_days: float
    insights:             List[str]
    generated_at:         datetime


# ── Experiments ───────────────────────────────────────────────────────────────

class ExperimentProposalOut(BaseModel):
    id:               str
    experiment_type:  str   # hook_style | pacing | cta_timing | duration | emotional_intensity
    hypothesis:       str
    suggested_action: str
    expected_outcome: str
    priority:         str
    confidence:       float
    basis:            str


class ExperimentsOut(BaseModel):
    channel_id:  str
    platform:    str
    proposals:   List[ExperimentProposalOut]
    next_focus:  str
    insights:    List[str]
    generated_at: datetime


# ── Platform Analysis ─────────────────────────────────────────────────────────

class PlatformStatsOut(BaseModel):
    platform:            str
    video_count:         int
    avg_viral_score:     float
    avg_completion_rate: float
    avg_engagement_rate: float
    avg_views:           float
    trend:               str


class PlatformAnalysisOut(BaseModel):
    channel_id:                  str
    platforms_analyzed:          List[str]
    strongest_platform:          Optional[str]
    platform_stats:              List[PlatformStatsOut]
    recommendations:             List[str]
    cross_platform_opportunities: List[str]
    generated_at:                datetime


# ── Content Plan ──────────────────────────────────────────────────────────────

class ContentSlotOut(BaseModel):
    day:               str
    suggested_format:  str
    hook_style:        str
    priority:          str
    rationale:         str


class ContentPlanOut(BaseModel):
    channel_id:         str
    platform:           str
    planning_horizon:   str   # "7 days"
    suggested_cadence:  str
    content_mix:        List[Dict[str, Any]]
    topic_directions:   List[str]
    avoid_patterns:     List[str]
    weekly_schedule:    List[ContentSlotOut]
    insights:           List[str]
    generated_at:       datetime


# ── Audience Evolution ────────────────────────────────────────────────────────

class AudienceEvolutionOut(BaseModel):
    channel_id:               str
    platform:                 str
    analysis_period_days:     float
    hook_saturation_detected: bool
    completion_trend:         str   # improving | stable | declining
    engagement_trend:         str
    pacing_adaptation_needed: bool
    audience_fatigue_level:   str   # none | low | medium | high
    recommended_adaptations:  List[str]
    insights:                 List[str]
    generated_at:             datetime


# ── Trend Opportunities ───────────────────────────────────────────────────────

class TrendOpportunityOut(BaseModel):
    id:                  str
    opportunity_type:    str
    title:               str
    description:         str
    momentum_score:      float   # 0–1
    confidence:          float
    recommended_action:  str


class TrendOpportunitiesOut(BaseModel):
    channel_id:    str
    platform:      str
    opportunities: List[TrendOpportunityOut]
    top_signal:    Optional[str]
    insights:      List[str]
    generated_at:  datetime


# ── Niche Intelligence (embedded in content plan / strategy) ──────────────────

class NicheOut(BaseModel):
    niche:           str
    avg_viral_score: float
    video_count:     int
    trend:           str   # rising | stable | declining


class NicheIntelligenceOut(BaseModel):
    channel_id:       str
    platform:         str
    niches_detected:  int
    top_niches:       List[NicheOut]
    saturated_niches: List[str]
    emerging_niches:  List[str]
    scalable_formats: List[Dict[str, Any]]
    insights:         List[str]
    generated_at:     datetime
