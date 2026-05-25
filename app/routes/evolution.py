"""
Autonomous Evolution & Self-Improvement Layer — API routes (Phase 13).

GET  /evolution/state
GET  /evolution/reflections
GET  /evolution/calibrations
GET  /evolution/fitness
GET  /evolution/strategies
GET  /evolution/orchestration-mutations
POST /evolution/run-cycle
GET  /evolution/live

Safety (Part 12):
  - Mutation cooldown: _CYCLE_COOLDOWN_SECONDS between run-cycle calls
  - Bounded evolution: all engine deltas are capped (enforced in services)
  - Rollback available: all mutations include rollback info
  - Anti-runaway: orchestration evolution depth cap
  - Confidence-gated: mutations blocked below threshold (enforced in services)
  - Force override: only bypasses cooldown, never bypasses safety bounds
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.evolution.cycles import (
    ConsensusCalibration,
    EvolutionCycle,
    EvolutionaryStrategyRecord,
    InfrastructureFitnessScore,
    OptimizationReflection,
    OrchestrationMutation,
)
from app.schemas.evolution.responses import (
    CalibrationPlanOut,
    ConsensusEvolutionOut,
    EvolutionCycleOut,
    EvolutionSnapshotOut,
    EvolutionaryStrategyOut,
    FitnessAssessmentOut,
    MetaOptimizationReportOut,
    OrchestrationEvolutionOut,
    PerformanceReflectionOut,
    RunCycleRequest,
    ThresholdAdjustmentOut,
    WeightCalibrationOut,
)
from app.services.evolution import (
    adaptive_calibration,
    consensus_evolution,
    evolutionary_strategy,
    infrastructure_fitness,
    live_evolution_state,
    meta_optimizer,
    orchestration_evolution,
    performance_reflection,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/evolution", tags=["Evolution"])

# ── Safety constants (Part 12) ────────────────────────────────────────────────
_CYCLE_COOLDOWN_SECONDS = 600   # 10 min between evolution cycle runs
_MAX_HISTORY_RECORDS    = 10    # cycles used for reflection history


# ── Serialization helpers ─────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _meta_opt_to_out(r: meta_optimizer.MetaOptimizationReport) -> MetaOptimizationReportOut:
    from app.schemas.evolution.responses import RefinementActionOut, SystemScoreOut
    return MetaOptimizationReportOut(
        report_id=r.report_id,
        channel_id=r.channel_id,
        platform=r.platform,
        system_scores=[SystemScoreOut(**s.to_dict()) for s in r.system_scores],
        refinement_actions=[RefinementActionOut(**a.to_dict()) for a in r.refinement_actions],
        weak_systems=r.weak_systems,
        strong_systems=r.strong_systems,
        overall_score=r.overall_score,
        efficiency_delta=r.efficiency_delta,
        confidence=r.confidence,
        mutations_blocked=r.mutations_blocked,
        explanation=r.explanation,
    )


def _consensus_evo_to_out(c: consensus_evolution.ConsensusEvolution) -> ConsensusEvolutionOut:
    return ConsensusEvolutionOut(
        evolution_id=c.evolution_id,
        channel_id=c.channel_id,
        platform=c.platform,
        calibrations=[WeightCalibrationOut(**cal.to_dict()) for cal in c.calibrations],
        current_weights=c.current_weights,
        proposed_weights=c.proposed_weights,
        conflict_reduction_estimate=c.conflict_reduction_estimate,
        applied_calibrations=c.applied_calibrations,
        suppressed_calibrations=c.suppressed_calibrations,
        uncertainty_flag=c.uncertainty_flag,
        confidence=c.confidence,
        rollback_available=c.rollback_available,
        explanation=c.explanation,
    )


def _orch_evo_to_out(o: orchestration_evolution.OrchestrationEvolution) -> OrchestrationEvolutionOut:
    from app.schemas.evolution.responses import PathwayMutationOut
    return OrchestrationEvolutionOut(
        evolution_id=o.evolution_id,
        channel_id=o.channel_id,
        platform=o.platform,
        current_topology=o.current_topology,
        proposed_topology=o.proposed_topology,
        mutations=[PathwayMutationOut(**m.to_dict()) for m in o.mutations],
        total_efficiency_gain=o.total_efficiency_gain,
        applied_mutations=o.applied_mutations,
        suppressed_mutations=o.suppressed_mutations,
        topology_is_optimal=o.topology_is_optimal,
        rollback_available=o.rollback_available,
        confidence=o.confidence,
        explanation=o.explanation,
    )


def _reflection_to_out(r: performance_reflection.PerformanceReflection) -> PerformanceReflectionOut:
    from app.schemas.evolution.responses import ReflectionInsightOut
    return PerformanceReflectionOut(
        reflection_id=r.reflection_id,
        channel_id=r.channel_id,
        platform=r.platform,
        insights=[ReflectionInsightOut(**i.to_dict()) for i in r.insights],
        success_patterns=r.success_patterns,
        failure_patterns=r.failure_patterns,
        recurring_mistakes=r.recurring_mistakes,
        learning_progress=r.learning_progress,
        diminishing_returns_detected=r.diminishing_returns_detected,
        cycles_analyzed=r.cycles_analyzed,
        confidence=r.confidence,
        strategic_summary=r.strategic_summary,
        explanation=r.explanation,
    )


def _calibration_to_out(c: adaptive_calibration.CalibrationPlan) -> CalibrationPlanOut:
    return CalibrationPlanOut(
        calibration_id=c.calibration_id,
        channel_id=c.channel_id,
        platform=c.platform,
        adjustments=[ThresholdAdjustmentOut(**a.to_dict()) for a in c.adjustments],
        applied_count=c.applied_count,
        suppressed_count=c.suppressed_count,
        rollback_state=c.rollback_state,
        overall_sensitivity_shift=c.overall_sensitivity_shift,
        confidence=c.confidence,
        explanation=c.explanation,
    )


def _strategy_to_out(s: evolutionary_strategy.EvolutionaryStrategy) -> EvolutionaryStrategyOut:
    from app.schemas.evolution.responses import GenerationComparisonOut, StrategyMutationOut
    return EvolutionaryStrategyOut(
        strategy_id=s.strategy_id,
        channel_id=s.channel_id,
        platform=s.platform,
        current_generation=s.current_generation,
        next_generation=s.next_generation,
        mutations=[StrategyMutationOut(**m.to_dict()) for m in s.mutations],
        comparison=(
            GenerationComparisonOut(**s.comparison.to_dict()) if s.comparison else None
        ),
        superior_patterns=s.superior_patterns,
        deprecated_patterns=s.deprecated_patterns,
        active_patterns=s.active_patterns,
        fitness_improvement=s.fitness_improvement,
        confidence=s.confidence,
        explanation=s.explanation,
    )


def _fitness_to_out(f: infrastructure_fitness.FitnessAssessment) -> FitnessAssessmentOut:
    from app.schemas.evolution.responses import FitnessDimensionOut
    return FitnessAssessmentOut(
        assessment_id=f.assessment_id,
        channel_id=f.channel_id,
        platform=f.platform,
        dimensions=[FitnessDimensionOut(**d.to_dict()) for d in f.dimensions],
        dimension_scores=f.dimension_scores,
        overall_fitness=f.overall_fitness,
        health_grade=f.health_grade,
        weak_dimensions=f.weak_dimensions,
        strong_dimensions=f.strong_dimensions,
        recommendations=f.recommendations,
        confidence=f.confidence,
        explanation=f.explanation,
    )


def _snap_to_out(s: live_evolution_state.EvolutionSnapshot) -> EvolutionSnapshotOut:
    return EvolutionSnapshotOut(**s.to_dict())


def _default_ctx(channel_id: str, platform: str) -> Dict[str, Any]:
    return {
        "channel_id":      channel_id,
        "platform":        platform,
        "health_score":    1.0,
        "urgency":         "low",
        "base_confidence": 0.60,
    }


# ── Read-only endpoints ────────────────────────────────────────────────────────

@router.get("/state", response_model=EvolutionSnapshotOut)
async def get_evolution_state():
    """Return the current live evolution state snapshot."""
    return _snap_to_out(live_evolution_state.current())


@router.get("/reflections", response_model=PerformanceReflectionOut)
async def get_reflections(
    channel_id: str = Query(...),
    platform: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Analyze cycle history for this channel and return a performance reflection.
    Reads recent cycle records from DB to build the history.
    """
    # Load recent cycles to build history
    result = await db.execute(
        select(EvolutionCycle)
        .where(EvolutionCycle.channel_id == channel_id)
        .order_by(desc(EvolutionCycle.created_at))
        .limit(_MAX_HISTORY_RECORDS)
    )
    records = result.scalars().all()

    history = [
        {
            "weak_systems":    r.weak_systems,
            "strong_systems":  r.strong_systems,
            "conflict_count":  0,
            "overall_fitness": r.overall_fitness,
            "applied_mutations": r.applied_mutations,
        }
        for r in reversed(records)
    ]

    ctx = _default_ctx(channel_id, platform)
    ref = performance_reflection.reflect(channel_id, platform, history, ctx)

    # Persist reflection
    rec = OptimizationReflection(
        reflection_id=ref.reflection_id,
        channel_id=channel_id,
        platform=platform,
        success_patterns=ref.success_patterns,
        failure_patterns=ref.failure_patterns,
        recurring_mistakes=ref.recurring_mistakes,
        learning_progress=ref.learning_progress,
        diminishing_returns_detected=ref.diminishing_returns_detected,
        cycles_analyzed=ref.cycles_analyzed,
        insights=[i.to_dict() for i in ref.insights],
        strategic_summary=ref.strategic_summary,
        confidence=ref.confidence,
        explanation=ref.explanation,
        raw_payload=ref.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_evolution_state.apply("performance_reflection", {
        "learning_progress":   ref.learning_progress,
        "diminishing_returns": ref.diminishing_returns_detected,
        "weak_systems":        ref.recurring_mistakes,
    })

    return _reflection_to_out(ref)


@router.get("/calibrations", response_model=CalibrationPlanOut)
async def get_calibrations(
    channel_id: str = Query(...),
    platform: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """Compute and return an adaptive threshold calibration plan."""
    ctx = _default_ctx(channel_id, platform)
    plan = adaptive_calibration.calibrate(channel_id, platform, ctx)

    await live_evolution_state.apply("adaptive_calibration", {
        "last_calibration_sensitivity": plan.overall_sensitivity_shift,
        "calibration_applied_count":    plan.applied_count,
    })

    return _calibration_to_out(plan)


@router.get("/fitness", response_model=FitnessAssessmentOut)
async def get_fitness(
    channel_id: str = Query(...),
    platform: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """Evaluate and return multi-dimensional infrastructure fitness."""
    ctx = _default_ctx(channel_id, platform)
    assessment = infrastructure_fitness.assess(channel_id, platform, ctx)

    rec = InfrastructureFitnessScore(
        assessment_id=assessment.assessment_id,
        channel_id=channel_id,
        platform=platform,
        dimension_scores=assessment.dimension_scores,
        overall_fitness=assessment.overall_fitness,
        health_grade=assessment.health_grade,
        weak_dimensions=assessment.weak_dimensions,
        strong_dimensions=assessment.strong_dimensions,
        recommendations=assessment.recommendations,
        confidence=assessment.confidence,
        explanation=assessment.explanation,
        raw_payload=assessment.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_evolution_state.apply("infrastructure_fitness", {
        "overall_fitness":   assessment.overall_fitness,
        "health_grade":      assessment.health_grade,
        "weak_dimensions":   assessment.weak_dimensions,
        "strong_dimensions": assessment.strong_dimensions,
    })

    return _fitness_to_out(assessment)


@router.get("/strategies", response_model=EvolutionaryStrategyOut)
async def get_strategies(
    channel_id: str = Query(...),
    platform: str = Query(...),
    current_generation: int = Query(1, ge=1),
    db: AsyncSession = Depends(get_db),
):
    """Evolve strategy patterns and return the next-generation strategy."""
    ctx = _default_ctx(channel_id, platform)
    strat = evolutionary_strategy.evolve(
        channel_id=channel_id,
        platform=platform,
        current_generation=current_generation,
        context=ctx,
    )

    rec = EvolutionaryStrategyRecord(
        strategy_id=strat.strategy_id,
        channel_id=channel_id,
        platform=platform,
        current_generation=strat.current_generation,
        next_generation=strat.next_generation,
        mutations=[m.to_dict() for m in strat.mutations],
        superior_patterns=strat.superior_patterns,
        deprecated_patterns=strat.deprecated_patterns,
        active_patterns=strat.active_patterns,
        fitness_improvement=strat.fitness_improvement,
        confidence=strat.confidence,
        explanation=strat.explanation,
        raw_payload=strat.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_evolution_state.apply("evolutionary_strategy", {
        "strategy_generation":      strat.next_generation,
        "active_strategy_patterns": strat.active_patterns,
        "deprecated_patterns":      strat.deprecated_patterns,
    })

    return _strategy_to_out(strat)


@router.get("/orchestration-mutations", response_model=OrchestrationEvolutionOut)
async def get_orchestration_mutations(
    channel_id: str = Query(...),
    platform: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """Propose orchestration topology mutations for this channel."""
    ctx = _default_ctx(channel_id, platform)
    evo = orchestration_evolution.evolve(channel_id, platform, context=ctx)

    rec = OrchestrationMutation(
        evolution_id=evo.evolution_id,
        channel_id=channel_id,
        platform=platform,
        current_topology=evo.current_topology,
        proposed_topology=evo.proposed_topology,
        mutations=[m.to_dict() for m in evo.mutations],
        total_efficiency_gain=evo.total_efficiency_gain,
        applied_mutations=evo.applied_mutations,
        suppressed_mutations=evo.suppressed_mutations,
        topology_is_optimal=evo.topology_is_optimal,
        confidence=evo.confidence,
        explanation=evo.explanation,
        raw_payload=evo.to_dict(),
    )
    db.add(rec)
    await db.commit()

    return _orch_evo_to_out(evo)


# ── Evolution cycle ────────────────────────────────────────────────────────────

@router.post("/run-cycle", response_model=EvolutionCycleOut)
async def run_evolution_cycle(
    req: RunCycleRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Run a full evolution cycle across all engines.
    Safety: 10-minute cooldown enforced between cycles unless force=True.
    force=True bypasses cooldown but NOT bounded safety constraints.
    """
    channel_id = req.channel_id
    platform   = req.platform

    # ── Safety gate: cooldown check ──────────────────────────────────────────
    if not req.force and live_evolution_state.is_in_cooldown(_CYCLE_COOLDOWN_SECONDS):
        snap = live_evolution_state.current()
        cooldown_until = snap.cooldown_until or "unknown"
        raise HTTPException(
            status_code=429,
            detail=(
                f"Evolution cycle cooldown active until {cooldown_until}. "
                f"Use force=true to override (bounds still enforced)."
            ),
        )

    cycle_id = str(uuid.uuid4())[:8]
    ctx = req.context or _default_ctx(channel_id, platform)

    # Load cycle history for reflection
    result = await db.execute(
        select(EvolutionCycle)
        .where(EvolutionCycle.channel_id == channel_id)
        .order_by(desc(EvolutionCycle.created_at))
        .limit(_MAX_HISTORY_RECORDS)
    )
    past_cycles = result.scalars().all()
    history = [
        {
            "weak_systems":    r.weak_systems,
            "strong_systems":  r.strong_systems,
            "conflict_count":  0,
            "overall_fitness": r.overall_fitness,
            "applied_mutations": r.applied_mutations,
        }
        for r in reversed(past_cycles)
    ]
    prev_scores = {
        r.overall_score: r.overall_score for r in past_cycles[:1]
    } if past_cycles else {}

    # ── Run all evolution engines ─────────────────────────────────────────────
    meta_report   = meta_optimizer.evaluate(channel_id, platform, ctx, prev_scores or None)
    cons_evo      = consensus_evolution.evolve(channel_id, platform, ctx)
    orch_evo      = orchestration_evolution.evolve(
        channel_id, platform,
        current_topology=req.current_topology,
        context=ctx,
    )
    perf_ref      = performance_reflection.reflect(channel_id, platform, history, ctx)
    calib_plan    = adaptive_calibration.calibrate(channel_id, platform, ctx)
    strat_evo     = evolutionary_strategy.evolve(
        channel_id, platform,
        current_generation=req.current_generation,
        active_patterns=req.active_patterns,
        context=ctx,
    )

    # Fitness context enriched with engine outputs
    fitness_ctx = {
        **ctx,
        "weak_systems":              meta_report.weak_systems,
        "learning_progress":         perf_ref.learning_progress,
        "diminishing_returns_detected": perf_ref.diminishing_returns_detected,
        "cycles_analyzed":           perf_ref.cycles_analyzed,
        "overall_fitness":           live_evolution_state.current().overall_fitness,
    }
    fit_assessment = infrastructure_fitness.assess(channel_id, platform, fitness_ctx)

    # Total mutations
    total_applied    = (
        sum(1 for a in meta_report.refinement_actions if a.safe_to_apply)
        + cons_evo.applied_calibrations
        + orch_evo.applied_mutations
        + calib_plan.applied_count
        + len(strat_evo.superior_patterns)
    )
    total_suppressed = (
        meta_report.mutations_blocked
        + cons_evo.suppressed_calibrations
        + orch_evo.suppressed_mutations
        + calib_plan.suppressed_count
    )

    # ── Persist evolution cycle record ────────────────────────────────────────
    cycle_rec = EvolutionCycle(
        cycle_id=cycle_id,
        channel_id=channel_id,
        platform=platform,
        overall_score=meta_report.overall_score,
        efficiency_delta=meta_report.efficiency_delta,
        weak_systems=meta_report.weak_systems,
        strong_systems=meta_report.strong_systems,
        mutations_blocked=meta_report.mutations_blocked,
        overall_fitness=fit_assessment.overall_fitness,
        health_grade=fit_assessment.health_grade,
        strategy_generation=strat_evo.next_generation,
        active_strategy_patterns=strat_evo.active_patterns,
        deprecated_patterns=strat_evo.deprecated_patterns,
        applied_mutations=total_applied,
        suppressed_mutations=total_suppressed,
        calibration_sensitivity=calib_plan.overall_sensitivity_shift,
        cooldown_applied=True,
        confidence=meta_report.confidence,
        explanation=meta_report.explanation,
        raw_payload={
            "meta_optimization":    meta_report.to_dict(),
            "consensus_evolution":  cons_evo.to_dict(),
            "orchestration_evolution": orch_evo.to_dict(),
            "performance_reflection": perf_ref.to_dict(),
            "calibration":          calib_plan.to_dict(),
            "strategy":             strat_evo.to_dict(),
            "fitness":              fit_assessment.to_dict(),
        },
    )
    db.add(cycle_rec)
    await db.commit()

    # ── Engage cooldown ───────────────────────────────────────────────────────
    engine = live_evolution_state.get_engine()
    await engine.start_cooldown(_CYCLE_COOLDOWN_SECONDS)

    # ── Update live evolution state ───────────────────────────────────────────
    await live_evolution_state.apply("run_cycle", {
        "cycle_active":             False,
        "current_generation":       strat_evo.next_generation,
        "cycles_completed":         live_evolution_state.current().cycles_completed + 1,
        "last_cycle_at":            __import__("time").time(),
        "overall_fitness":          fit_assessment.overall_fitness,
        "health_grade":             fit_assessment.health_grade,
        "weak_dimensions":          fit_assessment.weak_dimensions,
        "strong_dimensions":        fit_assessment.strong_dimensions,
        "pending_mutations":        total_suppressed,
        "applied_mutations":        total_applied,
        "suppressed_mutations":     total_suppressed,
        "mutations_blocked":        meta_report.mutations_blocked,
        "learning_progress":        perf_ref.learning_progress,
        "diminishing_returns":      perf_ref.diminishing_returns_detected,
        "weak_systems":             meta_report.weak_systems,
        "strong_systems":           meta_report.strong_systems,
        "last_calibration_sensitivity": calib_plan.overall_sensitivity_shift,
        "calibration_applied_count": calib_plan.applied_count,
        "active_strategy_patterns": strat_evo.active_patterns,
        "deprecated_patterns":      strat_evo.deprecated_patterns,
        "strategy_generation":      strat_evo.next_generation,
        "overall_confidence":       meta_report.confidence,
        "uncertainty_flag":         cons_evo.uncertainty_flag,
        "explanation":              f"Cycle {cycle_id} complete.",
    })

    snap = live_evolution_state.current()

    return EvolutionCycleOut(
        cycle_id=cycle_id,
        channel_id=channel_id,
        platform=platform,
        meta_optimization=_meta_opt_to_out(meta_report),
        consensus_evolution=_consensus_evo_to_out(cons_evo),
        orchestration_evolution=_orch_evo_to_out(orch_evo),
        performance_reflection=_reflection_to_out(perf_ref),
        calibration=_calibration_to_out(calib_plan),
        strategy=_strategy_to_out(strat_evo),
        fitness=_fitness_to_out(fit_assessment),
        live_state=_snap_to_out(snap),
        cooldown_applied=True,
        generated_at=_now(),
    )


@router.get("/live", response_model=EvolutionSnapshotOut)
async def get_live_evolution():
    """Return the real-time live evolution state (low-latency, no DB)."""
    return _snap_to_out(live_evolution_state.current())
