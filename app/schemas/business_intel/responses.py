"""Pydantic schemas — Phase 19 Generalized Business Intelligence Layer."""
from __future__ import annotations
from pydantic import BaseModel, ConfigDict
from typing import Any


class _NsBase(BaseModel):
    model_config = ConfigDict(protected_namespaces=())


# ── Marketing Funnel ──────────────────────────────────────────────────────────

class FunnelStageSchema(BaseModel):
    stage_id: str
    name: str
    estimated_volume: int
    conversion_rate: float
    drop_off_rate: float
    main_friction: str
    optimization_lever: str
    revenue_impact: float


class MarketingFunnelSchema(BaseModel):
    report_id: str
    business_type: str
    platform: str
    stages: list[FunnelStageSchema]
    overall_funnel_efficiency: float
    biggest_leak_stage: str
    top_opportunities: list[str]
    estimated_monthly_revenue_potential: float
    confidence: float
    source: str


# ── Ad Campaign ───────────────────────────────────────────────────────────────

class CampaignPhaseSchema(BaseModel):
    phase_id: str
    name: str
    platform: str
    budget_pct: float
    budget_usd: float
    audience_size: int
    bid_strategy: str
    creative_format: str
    expected_cpm: float
    expected_ctr: float
    expected_roas: float
    duration_days: int


class AdCampaignSchema(BaseModel):
    plan_id: str
    objective: str
    total_budget_usd: float
    platforms: list[str]
    phases: list[CampaignPhaseSchema]
    recommended_launch_sequence: list[str]
    creative_guidelines: list[str]
    kpi_targets: dict[str, Any]
    expected_total_roas: float
    confidence: float
    source: str


# ── Brand Strategy ────────────────────────────────────────────────────────────

class BrandPillarSchema(_NsBase):
    pillar_id: str
    name: str
    description: str
    content_expressions: list[str]
    strength_score: float


class BrandStrategySchema(BaseModel):
    strategy_id: str
    brand_name: str
    niche: str
    brand_archetype: str
    brand_voice: str
    tone_descriptors: list[str]
    positioning_statement: str
    differentiation_pillars: list[BrandPillarSchema]
    competitive_moat: list[str]
    messaging_hierarchy: list[str]
    content_themes: list[str]
    brand_risks: list[str]
    confidence: float
    source: str


# ── Revenue Optimization ──────────────────────────────────────────────────────

class RevenueStreamSchema(BaseModel):
    stream_id: str
    name: str
    category: str
    current_monthly_usd: float
    potential_monthly_usd: float
    activation_effort: str
    time_to_first_dollar_days: int
    scalability: float
    risk_level: float
    action_steps: list[str]


class RevenueOptimizationSchema(BaseModel):
    report_id: str
    business_profile: dict[str, Any]
    streams: list[RevenueStreamSchema]
    current_total_monthly_usd: float
    optimized_total_monthly_usd: float
    revenue_growth_multiplier: float
    priority_activation_order: list[str]
    diversification_score: float
    biggest_upside: str
    recommended_90_day_plan: list[str]
    confidence: float
    source: str


# ── Product-Market Fit ────────────────────────────────────────────────────────

class PMFSignalSchema(BaseModel):
    signal_id: str
    name: str
    category: str
    score: float
    evidence: str
    recommendation: str


class PMFReportSchema(_NsBase):
    report_id: str
    product_name: str
    product_type: str
    target_audience: str
    pmf_score: float
    pmf_verdict: str
    signals: list[PMFSignalSchema]
    market_size_estimate: str
    willingness_to_pay_range: str
    top_objections: list[str]
    validation_experiments: list[str]
    go_to_market_recommendation: str
    confidence: float
    source: str


# ── Business Expansion ────────────────────────────────────────────────────────

class ExpansionOpportunitySchema(BaseModel):
    opportunity_id: str
    name: str
    type: str
    opportunity_score: float
    effort_score: float
    time_to_value_days: int
    revenue_upside_usd: float
    key_requirements: list[str]
    risks: list[str]


class ExpansionPlanSchema(BaseModel):
    plan_id: str
    current_business: dict[str, Any]
    expansion_opportunities: list[ExpansionOpportunitySchema]
    recommended_first_move: str
    expansion_readiness_score: float
    sequencing_rationale: str
    success_metrics: list[str]
    total_addressable_expansion_value: float
    confidence: float
    source: str


# ── History ───────────────────────────────────────────────────────────────────

class BusinessIntelHistorySchema(BaseModel):
    marketing_funnels: list[dict]
    ad_campaigns: list[dict]
    brand_strategies: list[dict]
    revenue_optimizations: list[dict]
    pmf_reports: list[dict]
    expansion_plans: list[dict]
    total_records: int
