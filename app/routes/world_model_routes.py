"""Routes — Phase 18 World Modeling & Behavioral Simulation Layer."""
from __future__ import annotations
import time
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import select, desc

from app.database import get_session
from app.models.world_model.world_model_models import (
    AudienceSimulationRecord,
    CreatorEcosystemRecord,
    TrendCausalityRecord,
    FutureStateRecord,
    PsychologicalModelRecord,
    CrossPlatformForecastRecord,
)
from app.schemas.world_model.responses import (
    AudienceSimulationSchema,
    CreatorEcosystemSchema,
    TrendCausalityMapSchema,
    FutureStateSimulationSchema,
    PsychologicalEngagementSchema,
    CrossPlatformForecastSchema,
    WorldModelHistorySchema,
)
from app.services.world_model.audience_behavior_simulator import simulate as simulate_audience
from app.services.world_model.creator_ecosystem_modeler import model_ecosystem
from app.services.world_model.market_trend_causality_mapper import map_causality
from app.services.world_model.future_state_simulator import simulate_future
from app.services.world_model.psychological_engagement_modeler import model_engagement
from app.services.world_model.cross_platform_forecaster import forecast as forecast_platforms

router = APIRouter(prefix="/world-model", tags=["world-model"])

_COOLDOWN = 8.0
_last: dict[str, float] = {}


def _check_cooldown(key: str) -> None:
    now = time.time()
    if now - _last.get(key, 0) < _COOLDOWN:
        raise HTTPException(429, f"Cooldown active for {key}. Retry in a few seconds.")
    _last[key] = now


# ── 1. Audience Behavior Simulation ──────────────────────────────────────────

@router.post("/audience-simulation", response_model=AudienceSimulationSchema)
async def audience_simulation(body: dict):
    """Simulate how audience segments behave for a given content topic."""
    _check_cooldown("audience")
    topic    = str(body.get("topic", "general"))
    platform = str(body.get("platform", "TikTok"))
    context  = dict(body.get("context", {}))

    result = await simulate_audience(topic, platform, context)

    async with get_session() as session:
        rec = AudienceSimulationRecord(
            simulation_id=result.simulation_id,
            content_topic=result.content_topic,
            platform=result.platform,
            predicted_completion_rate=result.predicted_completion_rate,
            predicted_engagement_rate=result.predicted_engagement_rate,
            predicted_viral_coeff=result.predicted_viral_coefficient,
            optimal_content_length=result.optimal_content_length,
            best_hook_style=result.best_hook_style,
            segments=[s.__dict__ for s in result.segments],
            drop_off_seconds=result.drop_off_seconds,
            insights=result.insights,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return AudienceSimulationSchema(**result.to_dict())


# ── 2. Creator Ecosystem Modeling ─────────────────────────────────────────────

@router.post("/creator-ecosystem", response_model=CreatorEcosystemSchema)
async def creator_ecosystem(body: dict):
    """Model the competitive/collaborative creator ecosystem for a niche."""
    _check_cooldown("ecosystem")
    niche    = str(body.get("niche", "general"))
    platform = str(body.get("platform", "TikTok"))
    context  = dict(body.get("context", {}))

    result = await model_ecosystem(niche, platform, context)

    async with get_session() as session:
        rec = CreatorEcosystemRecord(
            model_id=result.model_id,
            niche=result.niche,
            platform=result.platform,
            saturation_score=result.saturation_score,
            opportunity_score=result.opportunity_score,
            total_active_creators=result.total_active_creators,
            growth_trajectory=result.growth_trajectory,
            competitor_profiles=[p.__dict__ for p in result.competitor_profiles],
            best_differentiation_angles=result.best_differentiation_angles,
            collaboration_opportunities=result.collaboration_opportunities,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return CreatorEcosystemSchema(**result.to_dict())


# ── 3. Market Trend Causality Mapping ────────────────────────────────────────

@router.post("/market-trends", response_model=TrendCausalityMapSchema)
async def market_trend_causality(body: dict):
    """Map causal chains for a market trend on a given platform."""
    _check_cooldown("trends")
    topic    = str(body.get("topic", "general"))
    platform = str(body.get("platform", "TikTok"))
    context  = dict(body.get("context", {}))

    result = await map_causality(topic, platform, context)

    async with get_session() as session:
        rec = TrendCausalityRecord(
            map_id=result.map_id,
            topic=result.topic,
            platform=result.platform,
            trend_direction=result.trend_direction,
            trend_velocity=result.trend_velocity,
            causal_chain=[n.__dict__ for n in result.causal_chain],
            key_triggers=result.key_triggers,
            suppression_risks=result.suppression_risks,
            optimal_entry_window_days=result.optimal_entry_window_days,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return TrendCausalityMapSchema(**result.to_dict())


# ── 4. Strategic Future-State Simulation ──────────────────────────────────────

@router.post("/future-state", response_model=FutureStateSimulationSchema)
async def future_state_simulation(body: dict):
    """Simulate 4 strategic scenarios (optimistic/base/pessimistic/disruptive)."""
    _check_cooldown("future")
    current_state = dict(body.get("current_state", {}))
    horizon_days  = int(body.get("horizon_days", 90))
    context       = dict(body.get("context", {}))

    if horizon_days < 7:
        raise HTTPException(422, "horizon_days must be >= 7.")
    if horizon_days > 365:
        raise HTTPException(422, "horizon_days must be <= 365.")

    result = await simulate_future(current_state, horizon_days, context)

    async with get_session() as session:
        rec = FutureStateRecord(
            simulation_id=result.simulation_id,
            current_state=result.current_state,
            horizon_days=result.horizon_days,
            scenarios=[s.__dict__ for s in result.scenarios],
            recommended_scenario=result.recommended_scenario,
            critical_decision_points=result.critical_decision_points,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return FutureStateSimulationSchema(**result.to_dict())


# ── 5. Psychological Engagement Modeling ──────────────────────────────────────

@router.post("/psychological-engagement", response_model=PsychologicalEngagementSchema)
async def psychological_engagement(body: dict):
    """Model psychological levers (emotion, dopamine, FOMO) for content engagement."""
    _check_cooldown("psychology")
    topic         = str(body.get("topic", "general"))
    platform      = str(body.get("platform", "TikTok"))
    content_style = str(body.get("content_style", "educational"))
    context       = dict(body.get("context", {}))

    result = await model_engagement(topic, platform, content_style, context)

    async with get_session() as session:
        rec = PsychologicalModelRecord(
            model_id=result.model_id,
            topic=result.topic,
            platform=result.platform,
            content_style=content_style,
            dominant_emotion=result.dominant_emotion,
            emotional_arc=result.emotional_arc,
            levers=[l.__dict__ for l in result.levers],
            retention_score=result.retention_score,
            share_motivation_score=result.share_motivation_score,
            comment_trigger_score=result.comment_trigger_score,
            psychological_hook=result.psychological_hook,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return PsychologicalEngagementSchema(**result.to_dict())


# ── 6. Cross-Platform Ecosystem Forecast ──────────────────────────────────────

@router.post("/cross-platform-forecast", response_model=CrossPlatformForecastSchema)
async def cross_platform_forecast(body: dict):
    """Forecast growth propagation across TikTok, YouTube Shorts, Instagram Reels, Pinterest."""
    _check_cooldown("crossplatform")
    primary_platform = str(body.get("primary_platform", "TikTok"))
    niche            = str(body.get("niche", "general"))
    context          = dict(body.get("context", {}))

    result = await forecast_platforms(primary_platform, niche, context)

    async with get_session() as session:
        rec = CrossPlatformForecastRecord(
            forecast_id=result.forecast_id,
            primary_platform=result.primary_platform,
            niche=result.niche,
            platform_forecasts=[p.__dict__ for p in result.platform_forecasts],
            recommended_expansion_order=result.recommended_expansion_order,
            cross_platform_synergies=result.cross_platform_synergies,
            total_addressable_reach=result.total_addressable_reach,
            expansion_readiness_score=result.expansion_readiness_score,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return CrossPlatformForecastSchema(**result.to_dict())


# ── 7. History / Overview ─────────────────────────────────────────────────────

@router.get("/history", response_model=WorldModelHistorySchema)
async def world_model_history(limit: int = 10):
    """Return recent records from all Phase 18 simulation engines."""
    if limit < 1:
        limit = 1
    if limit > 50:
        limit = 50

    async with get_session() as session:
        async def _fetch(model, limit):
            rows = (await session.execute(
                select(model).order_by(desc(model.created_at)).limit(limit)
            )).scalars().all()
            return [
                {c.name: getattr(r, c.name) for c in r.__table__.columns}
                for r in rows
            ]

        aud  = await _fetch(AudienceSimulationRecord, limit)
        eco  = await _fetch(CreatorEcosystemRecord, limit)
        trd  = await _fetch(TrendCausalityRecord, limit)
        fst  = await _fetch(FutureStateRecord, limit)
        psy  = await _fetch(PsychologicalModelRecord, limit)
        cpf  = await _fetch(CrossPlatformForecastRecord, limit)

    total = sum(len(x) for x in [aud, eco, trd, fst, psy, cpf])
    return WorldModelHistorySchema(
        audience_simulations=aud,
        creator_ecosystems=eco,
        trend_causality_maps=trd,
        future_state_simulations=fst,
        psychological_models=psy,
        cross_platform_forecasts=cpf,
        total_records=total,
    )
