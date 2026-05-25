"""Routes — Phase 19 Generalized Business Intelligence Layer."""
from __future__ import annotations
import time
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import select, desc

from app.database import get_session
from app.models.business_intel.business_intel_models import (
    MarketingFunnelRecord,
    AdCampaignRecord,
    BrandStrategyRecord,
    RevenueOptimizationRecord,
    PMFRecord,
    ExpansionPlanRecord,
)
from app.schemas.business_intel.responses import (
    MarketingFunnelSchema,
    AdCampaignSchema,
    BrandStrategySchema,
    RevenueOptimizationSchema,
    PMFReportSchema,
    ExpansionPlanSchema,
    BusinessIntelHistorySchema,
)
from app.services.business_intel.marketing_funnel_intelligence import analyze_funnel
from app.services.business_intel.ad_campaign_orchestrator import orchestrate_campaign
from app.services.business_intel.brand_strategy_cognition import analyze_brand
from app.services.business_intel.revenue_optimizer import optimize_revenue
from app.services.business_intel.product_market_fit_analyzer import analyze_pmf
from app.services.business_intel.business_expansion_engine import plan_expansion

router = APIRouter(prefix="/business-intel", tags=["business-intel"])

_COOLDOWN = 8.0
_last: dict[str, float] = {}


def _check_cooldown(key: str) -> None:
    now = time.time()
    if now - _last.get(key, 0) < _COOLDOWN:
        raise HTTPException(429, f"Cooldown active for {key}. Retry in a few seconds.")
    _last[key] = now


# ── 1. Marketing Funnel Intelligence ─────────────────────────────────────────

@router.post("/marketing-funnel", response_model=MarketingFunnelSchema)
async def marketing_funnel(body: dict):
    """Analyze the full awareness→retention marketing funnel for a business."""
    _check_cooldown("funnel")
    business_type = str(body.get("business_type", "content creator"))
    platform      = str(body.get("platform", "TikTok"))
    context       = dict(body.get("context", {}))

    result = await analyze_funnel(business_type, platform, context)

    async with get_session() as session:
        rec = MarketingFunnelRecord(
            report_id=result.report_id,
            business_type=result.business_type,
            platform=result.platform,
            stages=[s.__dict__ for s in result.stages],
            overall_funnel_efficiency=result.overall_funnel_efficiency,
            biggest_leak_stage=result.biggest_leak_stage,
            top_opportunities=result.top_opportunities,
            estimated_monthly_revenue_potential=result.estimated_monthly_revenue_potential,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return MarketingFunnelSchema(**result.to_dict())


# ── 2. Ad Campaign Orchestration ─────────────────────────────────────────────

@router.post("/ad-campaign", response_model=AdCampaignSchema)
async def ad_campaign(body: dict):
    """Design and sequence an ad campaign across platforms with budget allocation."""
    _check_cooldown("adcampaign")
    objective   = str(body.get("objective", "product sales"))
    budget      = float(body.get("total_budget_usd", 1000.0))
    platforms   = list(body.get("platforms", ["TikTok", "Instagram"]))
    context     = dict(body.get("context", {}))

    if budget < 100:
        raise HTTPException(422, "total_budget_usd must be >= 100.")

    result = await orchestrate_campaign(objective, budget, platforms, context)

    async with get_session() as session:
        rec = AdCampaignRecord(
            plan_id=result.plan_id,
            objective=result.objective,
            total_budget_usd=result.total_budget_usd,
            platforms=result.platforms,
            phases=[p.__dict__ for p in result.phases],
            recommended_launch_sequence=result.recommended_launch_sequence,
            creative_guidelines=result.creative_guidelines,
            kpi_targets=result.kpi_targets,
            expected_total_roas=result.expected_total_roas,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return AdCampaignSchema(**result.to_dict())


# ── 3. Brand Strategy Cognition ───────────────────────────────────────────────

@router.post("/brand-strategy", response_model=BrandStrategySchema)
async def brand_strategy(body: dict):
    """Generate brand archetype, voice, positioning, and content strategy."""
    _check_cooldown("brand")
    brand_name = str(body.get("brand_name", "My Brand"))
    niche      = str(body.get("niche", "content creation"))
    context    = dict(body.get("context", {}))

    result = await analyze_brand(brand_name, niche, context)

    async with get_session() as session:
        rec = BrandStrategyRecord(
            strategy_id=result.strategy_id,
            brand_name=result.brand_name,
            niche=result.niche,
            brand_archetype=result.brand_archetype,
            brand_voice=result.brand_voice,
            tone_descriptors=result.tone_descriptors,
            positioning_statement=result.positioning_statement,
            differentiation_pillars=[p.__dict__ for p in result.differentiation_pillars],
            competitive_moat=result.competitive_moat,
            messaging_hierarchy=result.messaging_hierarchy,
            content_themes=result.content_themes,
            brand_risks=result.brand_risks,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return BrandStrategySchema(**result.to_dict())


# ── 4. Revenue Optimization ───────────────────────────────────────────────────

@router.post("/revenue-optimization", response_model=RevenueOptimizationSchema)
async def revenue_optimization(body: dict):
    """Model and optimize all revenue streams with 90-day activation roadmap."""
    _check_cooldown("revenue")
    business_profile = dict(body.get("business_profile", {}))
    context          = dict(body.get("context", {}))

    result = await optimize_revenue(business_profile, context)

    async with get_session() as session:
        rec = RevenueOptimizationRecord(
            report_id=result.report_id,
            business_profile=result.business_profile,
            streams=[s.__dict__ for s in result.streams],
            current_total_monthly_usd=result.current_total_monthly_usd,
            optimized_total_monthly_usd=result.optimized_total_monthly_usd,
            revenue_growth_multiplier=result.revenue_growth_multiplier,
            priority_activation_order=result.priority_activation_order,
            diversification_score=result.diversification_score,
            biggest_upside=result.biggest_upside,
            recommended_90_day_plan=result.recommended_90_day_plan,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return RevenueOptimizationSchema(**result.to_dict())


# ── 5. Product-Market Fit Analysis ───────────────────────────────────────────

@router.post("/product-market-fit", response_model=PMFReportSchema)
async def product_market_fit(body: dict):
    """Score product-market fit and generate validation experiments."""
    _check_cooldown("pmf")
    product_name    = str(body.get("product_name", "Online Course"))
    product_type    = str(body.get("product_type", "digital course"))
    target_audience = str(body.get("target_audience", "content creators"))
    context         = dict(body.get("context", {}))

    result = await analyze_pmf(product_name, product_type, target_audience, context)

    async with get_session() as session:
        rec = PMFRecord(
            report_id=result.report_id,
            product_name=result.product_name,
            product_type=result.product_type,
            target_audience=result.target_audience,
            pmf_score=result.pmf_score,
            pmf_verdict=result.pmf_verdict,
            signals=[s.__dict__ for s in result.signals],
            market_size_estimate=result.market_size_estimate,
            willingness_to_pay_range=result.willingness_to_pay_range,
            top_objections=result.top_objections,
            validation_experiments=result.validation_experiments,
            go_to_market_recommendation=result.go_to_market_recommendation,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return PMFReportSchema(**result.to_dict())


# ── 6. Business Expansion Planning ───────────────────────────────────────────

@router.post("/expansion-plan", response_model=ExpansionPlanSchema)
async def expansion_plan(body: dict):
    """Map expansion pathways beyond current business (markets, products, geography)."""
    _check_cooldown("expansion")
    current_business = dict(body.get("current_business", {}))
    context          = dict(body.get("context", {}))

    result = await plan_expansion(current_business, context)

    async with get_session() as session:
        rec = ExpansionPlanRecord(
            plan_id=result.plan_id,
            current_business=result.current_business,
            expansion_opportunities=[o.__dict__ for o in result.expansion_opportunities],
            recommended_first_move=result.recommended_first_move,
            expansion_readiness_score=result.expansion_readiness_score,
            sequencing_rationale=result.sequencing_rationale,
            success_metrics=result.success_metrics,
            total_addressable_expansion_value=result.total_addressable_expansion_value,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return ExpansionPlanSchema(**result.to_dict())


# ── 7. History ────────────────────────────────────────────────────────────────

@router.get("/history", response_model=BusinessIntelHistorySchema)
async def business_intel_history(limit: int = 10):
    """Return recent records from all Phase 19 business intelligence engines."""
    limit = max(1, min(limit, 50))

    async with get_session() as session:
        async def _fetch(model, lim):
            rows = (await session.execute(
                select(model).order_by(desc(model.created_at)).limit(lim)
            )).scalars().all()
            return [
                {c.name: getattr(r, c.name) for c in r.__table__.columns}
                for r in rows
            ]

        funnels   = await _fetch(MarketingFunnelRecord, limit)
        campaigns = await _fetch(AdCampaignRecord, limit)
        brands    = await _fetch(BrandStrategyRecord, limit)
        revenues  = await _fetch(RevenueOptimizationRecord, limit)
        pmfs      = await _fetch(PMFRecord, limit)
        expansions = await _fetch(ExpansionPlanRecord, limit)

    total = sum(len(x) for x in [funnels, campaigns, brands, revenues, pmfs, expansions])
    return BusinessIntelHistorySchema(
        marketing_funnels=funnels,
        ad_campaigns=campaigns,
        brand_strategies=brands,
        revenue_optimizations=revenues,
        pmf_reports=pmfs,
        expansion_plans=expansions,
        total_records=total,
    )
