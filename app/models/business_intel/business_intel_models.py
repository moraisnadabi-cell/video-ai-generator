"""DB models — Phase 19 Generalized Business Intelligence Layer."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, JSON, DateTime, Text

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class MarketingFunnelRecord(Base):
    __tablename__ = "bi_marketing_funnels"
    id                                 = Column(Integer, primary_key=True, autoincrement=True)
    report_id                          = Column(String(64), unique=True, index=True)
    business_type                      = Column(String(128), index=True)
    platform                           = Column(String(64), index=True)
    stages                             = Column(JSON)
    overall_funnel_efficiency          = Column(Float)
    biggest_leak_stage                 = Column(String(64))
    top_opportunities                  = Column(JSON)
    estimated_monthly_revenue_potential = Column(Float)
    confidence                         = Column(Float)
    source                             = Column(String(32))
    created_at                         = Column(DateTime(timezone=True), default=_now, index=True)


class AdCampaignRecord(Base):
    __tablename__ = "bi_ad_campaigns"
    id                           = Column(Integer, primary_key=True, autoincrement=True)
    plan_id                      = Column(String(64), unique=True, index=True)
    objective                    = Column(String(255), index=True)
    total_budget_usd             = Column(Float)
    platforms                    = Column(JSON)
    phases                       = Column(JSON)
    recommended_launch_sequence  = Column(JSON)
    creative_guidelines          = Column(JSON)
    kpi_targets                  = Column(JSON)
    expected_total_roas          = Column(Float)
    confidence                   = Column(Float)
    source                       = Column(String(32))
    created_at                   = Column(DateTime(timezone=True), default=_now, index=True)


class BrandStrategyRecord(Base):
    __tablename__ = "bi_brand_strategies"
    id                       = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id              = Column(String(64), unique=True, index=True)
    brand_name               = Column(String(255), index=True)
    niche                    = Column(String(255), index=True)
    brand_archetype          = Column(String(64))
    brand_voice              = Column(String(128))
    tone_descriptors         = Column(JSON)
    positioning_statement    = Column(Text)
    differentiation_pillars  = Column(JSON)
    competitive_moat         = Column(JSON)
    messaging_hierarchy      = Column(JSON)
    content_themes           = Column(JSON)
    brand_risks              = Column(JSON)
    confidence               = Column(Float)
    source                   = Column(String(32))
    created_at               = Column(DateTime(timezone=True), default=_now, index=True)


class RevenueOptimizationRecord(Base):
    __tablename__ = "bi_revenue_optimizations"
    id                            = Column(Integer, primary_key=True, autoincrement=True)
    report_id                     = Column(String(64), unique=True, index=True)
    business_profile              = Column(JSON)
    streams                       = Column(JSON)
    current_total_monthly_usd     = Column(Float)
    optimized_total_monthly_usd   = Column(Float)
    revenue_growth_multiplier     = Column(Float)
    priority_activation_order     = Column(JSON)
    diversification_score         = Column(Float)
    biggest_upside                = Column(Text)
    recommended_90_day_plan       = Column(JSON)
    confidence                    = Column(Float)
    source                        = Column(String(32))
    created_at                    = Column(DateTime(timezone=True), default=_now, index=True)


class PMFRecord(Base):
    __tablename__ = "bi_pmf_reports"
    id                          = Column(Integer, primary_key=True, autoincrement=True)
    report_id                   = Column(String(64), unique=True, index=True)
    product_name                = Column(String(255), index=True)
    product_type                = Column(String(128))
    target_audience             = Column(String(255))
    pmf_score                   = Column(Float, index=True)
    pmf_verdict                 = Column(String(32))
    signals                     = Column(JSON)
    market_size_estimate        = Column(String(128))
    willingness_to_pay_range    = Column(String(64))
    top_objections              = Column(JSON)
    validation_experiments      = Column(JSON)
    go_to_market_recommendation = Column(Text)
    confidence                  = Column(Float)
    source                      = Column(String(32))
    created_at                  = Column(DateTime(timezone=True), default=_now, index=True)


class ExpansionPlanRecord(Base):
    __tablename__ = "bi_expansion_plans"
    id                                  = Column(Integer, primary_key=True, autoincrement=True)
    plan_id                             = Column(String(64), unique=True, index=True)
    current_business                    = Column(JSON)
    expansion_opportunities             = Column(JSON)
    recommended_first_move              = Column(Text)
    expansion_readiness_score           = Column(Float)
    sequencing_rationale                = Column(Text)
    success_metrics                     = Column(JSON)
    total_addressable_expansion_value   = Column(Float)
    confidence                          = Column(Float)
    source                              = Column(String(32))
    created_at                          = Column(DateTime(timezone=True), default=_now, index=True)
