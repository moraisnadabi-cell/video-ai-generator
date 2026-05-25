"""
Strategic Scoring routes — Phase 16 Cognitive Economy Layer.
Endpoints: opportunity scoring, forecast, risk assessment, compute allocation,
efficiency, telemetry, and simulation suite.
"""
from __future__ import annotations

import logging
import time
import uuid
from typing import Dict

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.economy.responses import (
    OpportunityScoringResultOut, EconomicForecastOut, RiskAssessmentOut,
    AllocationPlanOut, EfficiencyReportOut, ScalingPlanOut,
    EconomyTelemetryOut, SimulationReportOut,
    OpportunityScoreRequest, ForecastRequest, RiskRequest, AllocateRequest,
)
from app.services.economy import opportunity_scoring_engine  as _osc
from app.services.economy import economic_forecasting_engine as _fc
from app.services.economy import strategic_risk_evaluator    as _risk
from app.services.economy import strategic_compute_allocator as _alloc
from app.services.economy import compute_efficiency_engine   as _eff
from app.services.economy import adaptive_scaling_engine     as _scale
from app.services.economy import economy_telemetry           as _tel
from app.services.economy import economy_simulation_suite    as _sim

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/economy/strategy", tags=["economy-strategy"])

_COOLDOWN: Dict[str, float] = {}
_COOLDOWN_S = 30.0


def _cooldown_ok(key: str) -> bool:
    return (time.time() - _COOLDOWN.get(key, 0)) >= _COOLDOWN_S


def _set_cd(key: str) -> None:
    _COOLDOWN[key] = time.time()


# ── GET endpoints ─────────────────────────────────────────────────────────────

@router.get("/telemetry", response_model=EconomyTelemetryOut)
async def economy_telemetry():
    snap = _tel.collect()
    return snap.to_dict()


@router.get("/simulation", response_model=SimulationReportOut)
async def run_simulation():
    key = "simulation"
    if not _cooldown_ok(key):
        remaining = int(_COOLDOWN_S - (time.time() - _COOLDOWN.get(key, 0)))
        return JSONResponse(status_code=429,
                            content={"detail": f"Simulation cooldown. Retry in {remaining}s."})
    _set_cd(key)
    report = _sim.run_suite()
    return report.to_dict()


# ── POST endpoints ────────────────────────────────────────────────────────────

@router.post("/opportunities/score", response_model=OpportunityScoringResultOut)
async def score_opportunities(
    payload: OpportunityScoreRequest,
    db: AsyncSession = Depends(get_db),
):
    result = _osc.evaluate(payload.opportunities, payload.history_by_type)

    for opp in result.opportunities[:5]:
        from app.models.economy.strategic_value_models import StrategicOpportunityRecord
        rec = StrategicOpportunityRecord(
            opportunity_id=opp.opportunity_id,
            description=opp.description[:500],
            category=opp.category,
            score=opp.composite,
            risk_score=opp.risk_score,
            roi_estimate=opp.roi_estimate,
            time_horizon=opp.time_horizon,
            confidence=opp.confidence,
            factors={"rank": opp.rank, "ltv": opp.ltv_estimate},
            recommendations=opp.recommendations,
        )
        db.add(rec)
    await db.commit()

    from app.models.economy.economic_models import EconomicScoreRecord
    score_rec = EconomicScoreRecord(
        record_id=f"sr_{uuid.uuid4().hex[:10]}",
        agent_id="opportunity_engine",
        score_type="portfolio",
        score=result.portfolio_score,
        factors={"top": result.top_opportunity, "count": len(result.opportunities)},
        explanation=result.explanation,
    )
    db.add(score_rec)
    await db.commit()

    return result.to_dict()


@router.post("/forecast", response_model=EconomicForecastOut)
async def economic_forecast(payload: ForecastRequest):
    report = _fc.forecast(payload.history_by_type, payload.horizon)
    return report.to_dict()


@router.post("/risk", response_model=RiskAssessmentOut)
async def risk_assessment(payload: RiskRequest):
    report = _risk.assess(payload.entities)
    return report.to_dict()


@router.post("/allocate", response_model=AllocationPlanOut)
async def compute_allocate(
    payload: AllocateRequest,
    db: AsyncSession = Depends(get_db),
):
    key = "allocate"
    if not _cooldown_ok(key):
        remaining = int(_COOLDOWN_S - (time.time() - _COOLDOWN.get(key, 0)))
        return JSONResponse(status_code=429,
                            content={"detail": f"Allocation cooldown. Retry in {remaining}s."})
    _set_cd(key)

    plan = _alloc.allocate(payload.requests, payload.available_by_type)

    for g in plan.grants:
        from app.models.economy.resource_models import ComputeAllocationRecord
        rec = ComputeAllocationRecord(
            allocation_id=g.grant_id,
            agent_id=g.agent_id,
            resource_type=g.resource_type,
            quantity=g.granted,
            priority=g.strategic_score,
            strategic_value=g.strategic_score,
            efficiency=g.grant_ratio,
            status="active",
            metadata_={"priority_rank": g.priority_rank},
        )
        db.add(rec)
    await db.commit()

    return plan.to_dict()


@router.post("/efficiency", response_model=EfficiencyReportOut)
async def efficiency_assessment(payload: dict):
    allocations = payload.get("allocations", [])
    report = _eff.assess(allocations)
    return report.to_dict()


@router.post("/scaling", response_model=ScalingPlanOut)
async def scaling_plan(payload: dict):
    key = "scaling"
    if not _cooldown_ok(key):
        remaining = int(_COOLDOWN_S - (time.time() - _COOLDOWN.get(key, 0)))
        return JSONResponse(status_code=429,
                            content={"detail": f"Scaling cooldown. Retry in {remaining}s."})
    _set_cd(key)

    utilization = payload.get("utilization_by_type", {})
    capacities  = payload.get("capacity_by_type", {})
    plan = _scale.plan(utilization, capacities)
    return plan.to_dict()
