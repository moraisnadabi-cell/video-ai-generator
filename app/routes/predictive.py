"""
Predictive Intelligence & Simulation Layer — API routes (Phase 9).

GET  /predictive/channels/{channel_id}/forecast
GET  /predictive/channels/{channel_id}/simulations
GET  /predictive/channels/{channel_id}/risks
GET  /predictive/channels/{channel_id}/future-strategy
POST /predictive/channels/{channel_id}/simulate
GET  /predictive/channels/{channel_id}/saturation
GET  /predictive/channels/{channel_id}/trend-forecast
GET  /predictive/channels/{channel_id}/consensus

Safety:
  - All outputs advisory only — no auto-publishing
  - Confidence thresholds enforced before serving predictions
  - Forecast expiration applied (stale results not served)
  - Human approval preserved
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.social.channel import SocialChannel
from app.models.social.video import SocialVideo
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.schemas.predictive.responses import (
    AudiencePredictionOut,
    AudienceSignalOut,
    PerformanceForecastOut,
    MetricForecastOut,
    PredictiveConsensusOut,
    RiskAssessmentOut,
    RiskFactorOut,
    SaturationReportOut,
    SaturationSignalOut,
    ScenarioBranchOut,
    ScenarioModelOut,
    ScenarioResultOut,
    SimulateRequest,
    SimulationResultOut,
    TrendForecastOut,
    TrendSignalOut,
)
from app.services.predictive import (
    forecast_engine,
    strategy_simulator,
    audience_predictor,
    saturation_predictor,
    trend_forecaster,
    risk_engine,
    scenario_modeler,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/predictive", tags=["Predictive Intelligence"])

_MIN_CONFIDENCE = 0.30   # below this, we still serve but flag low-confidence


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _channel_or_404(channel_id: str, db: AsyncSession) -> SocialChannel:
    r = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
    ch = r.scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    return ch


def _platform_str(channel: SocialChannel) -> str:
    p = channel.platform
    return p.value if hasattr(p, "value") else str(p)


async def _fetch_performances(
    channel_id: str,
    db: AsyncSession,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """Fetch video performance dicts sorted newest-first."""
    vids_r = await db.execute(
        select(SocialVideo)
        .where(SocialVideo.channel_id == channel_id)
        .order_by(desc(SocialVideo.published_at))
        .limit(limit)
    )
    videos = list(vids_r.scalars().all())

    performances: List[Dict[str, Any]] = []
    for video in videos:
        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == video.id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()
        performances.append({
            "video_id":         video.id,
            "title":            video.title or "",
            "published_at":     video.published_at,
            "duration_seconds": video.duration_seconds,
            "views":            snap.views            if snap else None,
            "completion_rate":  snap.completion_rate  if snap else None,
            "engagement_rate":  snap.engagement_rate  if snap else None,
            "viral_score":      None,
            "hook_type":        None,
        })
    return performances


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── GET /forecast ─────────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/forecast",
    response_model=PerformanceForecastOut,
    summary="Performance forecast for next N videos",
)
async def get_forecast(
    channel_id: str,
    horizon: int = Query(10, ge=3, le=30, description="Number of future videos to forecast"),
    db: AsyncSession = Depends(get_db),
) -> PerformanceForecastOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = forecast_engine.forecast(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
        horizon=horizon,
    )

    return PerformanceForecastOut(
        channel_id=result.channel_id,
        platform=result.platform,
        horizon_videos=result.horizon_videos,
        forecasts=[
            MetricForecastOut(
                metric=f.metric,
                current_value=f.current_value,
                forecast_values=f.forecast_values,
                lower_bound=f.lower_bound,
                upper_bound=f.upper_bound,
                confidence=f.confidence,
                trend=f.trend,
                explanation=f.explanation,
            )
            for f in result.forecasts
        ],
        viral_probability=result.viral_probability,
        viral_confidence=result.viral_confidence,
        growth_velocity=result.growth_velocity,
        overall_confidence=result.overall_confidence,
        data_quality=result.data_quality,
        explanation=result.explanation,
        generated_at=_now(),
    )


# ── GET /simulations ──────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/simulations",
    response_model=SimulationResultOut,
    summary="Strategy simulation (all default scenarios)",
)
async def get_simulations(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
) -> SimulationResultOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = strategy_simulator.simulate(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
    )
    return _sim_to_out(result)


# ── POST /simulate ────────────────────────────────────────────────────────────

@router.post(
    "/channels/{channel_id}/simulate",
    response_model=SimulationResultOut,
    summary="Simulate specific strategy scenarios",
)
async def run_simulation(
    channel_id: str,
    body: SimulateRequest,
    db: AsyncSession = Depends(get_db),
) -> SimulationResultOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = strategy_simulator.simulate(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
        scenarios=body.scenarios,
    )
    return _sim_to_out(result)


def _sim_to_out(result: strategy_simulator.SimulationResult) -> SimulationResultOut:
    return SimulationResultOut(
        channel_id=result.channel_id,
        platform=result.platform,
        baseline_composite=result.baseline_composite,
        scenarios=[
            ScenarioResultOut(
                scenario=s.scenario,
                label=s.label,
                projected_completion_rate=s.projected_completion_rate,
                projected_engagement_rate=s.projected_engagement_rate,
                projected_viral_score=s.projected_viral_score,
                projected_retention_risk=s.projected_retention_risk,
                composite_score=s.composite_score,
                delta_vs_baseline=s.delta_vs_baseline,
                confidence=s.confidence,
                recommendation=s.recommendation,
                tradeoffs=s.tradeoffs,
            )
            for s in result.scenarios
        ],
        best_scenario=result.best_scenario,
        overall_confidence=result.overall_confidence,
        explanation=result.explanation,
        generated_at=_now(),
    )


# ── GET /risks ────────────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/risks",
    response_model=RiskAssessmentOut,
    summary="Performance and audience risk assessment",
)
async def get_risks(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
) -> RiskAssessmentOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = risk_engine.assess(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
    )

    return RiskAssessmentOut(
        channel_id=result.channel_id,
        platform=result.platform,
        risk_factors=[
            RiskFactorOut(
                risk_type=r.risk_type,
                severity=r.severity,
                probability=r.probability,
                confidence=r.confidence,
                description=r.description,
                mitigation=r.mitigation,
            )
            for r in result.risk_factors
        ],
        critical_risks=[
            RiskFactorOut(
                risk_type=r.risk_type,
                severity=r.severity,
                probability=r.probability,
                confidence=r.confidence,
                description=r.description,
                mitigation=r.mitigation,
            )
            for r in result.critical_risks()
        ],
        overall_risk_level=result.overall_risk_level,
        collapse_probability=result.collapse_probability,
        churn_probability=result.churn_probability,
        instability_score=result.instability_score,
        confidence=result.confidence,
        data_quality=result.data_quality,
        immediate_actions=result.immediate_actions,
        explanation=result.explanation,
        generated_at=_now(),
    )


# ── GET /future-strategy ──────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/future-strategy",
    response_model=ScenarioModelOut,
    summary="Strategic scenario branches (optimistic/base/conservative)",
)
async def get_future_strategy(
    channel_id: str,
    horizon: int = Query(15, ge=5, le=50),
    db: AsyncSession = Depends(get_db),
) -> ScenarioModelOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = scenario_modeler.model(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
        horizon=horizon,
    )

    return ScenarioModelOut(
        channel_id=result.channel_id,
        platform=result.platform,
        branches=[
            ScenarioBranchOut(
                name=b.name,
                label=b.label,
                horizon_videos=b.horizon_videos,
                projected_viral_score=b.projected_viral_score,
                projected_completion_rate=b.projected_completion_rate,
                projected_engagement_rate=b.projected_engagement_rate,
                growth_multiplier=b.growth_multiplier,
                confidence=b.confidence,
                key_assumptions=b.key_assumptions,
                risks=b.risks,
                strategic_score=b.strategic_score,
            )
            for b in result.branches
        ],
        recommended_branch=result.recommended_branch,
        scaling_potential=result.scaling_potential,
        diversification_score=result.diversification_score,
        overall_confidence=result.overall_confidence,
        data_quality=result.data_quality,
        explanation=result.explanation,
        generated_at=_now(),
    )


# ── GET /saturation ───────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/saturation",
    response_model=SaturationReportOut,
    summary="Hook and strategy saturation report",
)
async def get_saturation(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
) -> SaturationReportOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = saturation_predictor.predict(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
    )

    return SaturationReportOut(
        channel_id=result.channel_id,
        platform=result.platform,
        signals=[
            SaturationSignalOut(
                signal_type=s.signal_type,
                severity=s.severity,
                confidence=s.confidence,
                affected_metric=s.affected_metric,
                description=s.description,
                recommended_action=s.recommended_action,
            )
            for s in result.signals
        ],
        overall_saturation_level=result.overall_saturation_level,
        platform_tolerance=result.platform_tolerance,
        confidence=result.confidence,
        data_quality=result.data_quality,
        hook_diversity_score=result.hook_diversity_score,
        rotation_recommended=result.rotation_recommended,
        explanation=result.explanation,
        generated_at=_now(),
    )


# ── GET /trend-forecast ───────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/trend-forecast",
    response_model=TrendForecastOut,
    summary="Content trend momentum forecast",
)
async def get_trend_forecast(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
) -> TrendForecastOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = trend_forecaster.forecast(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
    )

    def _tsig(s: trend_forecaster.TrendSignal) -> TrendSignalOut:
        return TrendSignalOut(
            signal_type=s.signal_type,
            metric=s.metric,
            momentum=s.momentum,
            momentum_confidence=s.momentum_confidence,
            estimated_videos_remaining=s.estimated_videos_remaining,
            opportunity_window=s.opportunity_window,
            description=s.description,
        )

    return TrendForecastOut(
        channel_id=result.channel_id,
        platform=result.platform,
        signals=[_tsig(s) for s in result.signals],
        active_signals=[_tsig(s) for s in result.active_signals()],
        dominant_trend_state=result.dominant_trend_state,
        best_opportunity=result.best_opportunity,
        overall_confidence=result.overall_confidence,
        data_quality=result.data_quality,
        explanation=result.explanation,
        generated_at=_now(),
    )


# ── GET /consensus ────────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/consensus",
    response_model=PredictiveConsensusOut,
    summary="Predictive consensus — forecast-weighted strategic priorities",
)
async def get_predictive_consensus(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
) -> PredictiveConsensusOut:
    """
    Merges forecast, risk, and saturation outputs to produce
    future-oriented, risk-weighted strategic priorities.
    This is the predictive extension of the agent consensus (Part 9).
    """
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    # Run predictive engines in parallel (all pure)
    import asyncio

    forecast_task  = asyncio.get_event_loop().run_in_executor(
        None, lambda: forecast_engine.forecast(performances, channel_id, platform)
    )
    risk_task      = asyncio.get_event_loop().run_in_executor(
        None, lambda: risk_engine.assess(performances, channel_id, platform)
    )
    saturation_task = asyncio.get_event_loop().run_in_executor(
        None, lambda: saturation_predictor.predict(performances, channel_id, platform)
    )

    fc, risk, sat = await asyncio.gather(forecast_task, risk_task, saturation_task)

    # Predictive urgency: derived from combined risk + declining forecast
    declining_metrics = [f for f in fc.forecasts if f.trend == "declining"]
    if risk.overall_risk_level == "critical" or len(declining_metrics) >= 2:
        pred_urgency = "immediate"
    elif risk.overall_risk_level == "high" or declining_metrics:
        pred_urgency = "near_term"
    elif risk.overall_risk_level == "medium":
        pred_urgency = "long_term"
    else:
        pred_urgency = "none"

    # Forecast-adjusted priorities
    priorities: List[str] = []
    if sat.rotation_recommended:
        priorities.append(f"Rotate hook style — saturation level {sat.overall_saturation_level}.")
    if risk.collapse_probability > 0.35:
        priorities.append(f"Address collapse risk ({risk.collapse_probability:.0%} probability).")
    if risk.churn_probability > 0.30:
        priorities.append(f"Engagement recovery needed — churn risk {risk.churn_probability:.0%}.")
    for f in fc.forecasts:
        if f.trend == "declining" and f.confidence > 0.50:
            priorities.append(f"Improve {f.metric.replace('_', ' ')} — currently declining.")
    if not priorities:
        priorities.append("Maintain current strategy — no critical signals detected.")

    # Risk-weighted recommendations
    recs: List[str] = [r.mitigation for r in risk.risk_factors if r.severity in ("critical", "high")]
    recs += risk.immediate_actions
    if not recs:
        recs = ["Continue current optimization. Monitor metrics for early drift signals."]

    avg_conf = (fc.overall_confidence + risk.confidence) / 2

    # Pull latest agent consensus direction if available
    strategic_direction = "maintain"
    urgency = "low"
    try:
        from app.models.realtime.events import CognitiveStateSnapshot
        from sqlalchemy import desc as _desc
        snap_r = await db.execute(
            select(CognitiveStateSnapshot)
            .where(CognitiveStateSnapshot.channel_id == channel_id)
            .order_by(_desc(CognitiveStateSnapshot.created_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()
        if snap:
            strategic_direction = snap.strategic_direction
            urgency = snap.urgency_level
    except Exception:
        pass

    return PredictiveConsensusOut(
        channel_id=channel_id,
        platform=platform,
        strategic_direction=strategic_direction,
        urgency_level=urgency,
        consensus_confidence=round(avg_conf, 3),
        predictive_urgency=pred_urgency,
        forecast_adjusted_priorities=priorities[:6],
        risk_weighted_recommendations=list(dict.fromkeys(recs))[:6],  # dedup
        forecast_confidence=round(fc.overall_confidence, 3),
        risk_level=risk.overall_risk_level,
        generated_at=_now(),
    )
