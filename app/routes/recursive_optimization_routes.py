"""Routes for Phase 17 — Recursive Intelligence, Governance, Telemetry & Simulation."""
from __future__ import annotations
import time
from fastapi import APIRouter, HTTPException
from app.schemas.research.responses import (
    RecursiveOptimizationSchema,
    EvolutionReportSchema,
    EfficiencyScoreSchema,
    ResearchTelemetrySchema,
    StrategicTrackingSchema,
    RecursiveGovernanceSchema,
    ExperimentGuardrailSchema,
    SafetyBoundarySchema,
    RecursiveSimReportSchema,
    EvolutionSimReportSchema,
    ExperimentationDiagnosticsSchema,
)
from app.services.research.recursive_optimization_engine import run as run_recursive_opt
from app.services.research.strategic_evolution_controller import run_evolution_cycle
from app.services.research.intelligence_efficiency_scorer import score as eff_score
from app.services.research.methodology_evolution_engine import get_evolution_engine
from app.services.research.adaptive_research_optimizer import get_adaptive_optimizer
from app.services.research.research_telemetry import collect as collect_telemetry
from app.services.research.strategic_tracking_engine import track
from app.services.research.recursive_governance_engine import assess as govern
from app.services.research.experimentation_guardrails import check as guard_check
from app.services.research.safety_boundary_controller import check as safety_check
from app.services.research.recursive_simulation_suite import run as run_recursive_sim
from app.services.research.recursive_evolution_simulator import run as run_evo_sim

router = APIRouter(prefix="/research/recursive", tags=["research-recursive-intelligence"])

_last_opt = 0.0
_last_sim = 0.0
_COOLDOWN = 10.0


@router.post("/optimize", response_model=RecursiveOptimizationSchema)
async def recursive_optimize(body: dict):
    global _last_opt
    if time.time() - _last_opt < _COOLDOWN:
        raise HTTPException(429, "Cooldown active.")
    _last_opt = time.time()

    result = run_recursive_opt(
        initial_score=float(body.get("initial_score", 0.50)),
        hypothesis_count=int(body.get("hypothesis_count", 10)),
        max_generations=min(int(body.get("max_generations", 5)), 5),
    )
    return RecursiveOptimizationSchema(**result.to_dict())


@router.post("/evolve", response_model=EvolutionReportSchema)
async def evolution_cycle(body: dict):
    report = run_evolution_cycle(
        initial_score=float(body.get("initial_score", 0.50)),
        hypothesis_count=int(body.get("hypothesis_count", 10)),
        performance_feedback=float(body.get("performance_feedback", 0.60)),
        metrics=body.get("metrics"),
    )
    return EvolutionReportSchema(**report.to_dict())


@router.post("/efficiency", response_model=EfficiencyScoreSchema)
async def compute_efficiency(body: dict):
    result = eff_score(body.get("metrics", {}))
    return EfficiencyScoreSchema(**result.to_dict())


@router.get("/methodology", response_model=dict)
async def get_methodology():
    engine = get_evolution_engine()
    return engine.current().to_dict()


@router.post("/methodology/adapt", response_model=dict)
async def adapt_methodology(body: dict):
    optimizer = get_adaptive_optimizer()
    event = await optimizer.adapt(body.get("feedback", {}))
    if event:
        return {"adapted": True, "event": event.to_dict(), "weights": optimizer.current_weights()}
    return {"adapted": False, "weights": optimizer.current_weights()}


@router.get("/telemetry", response_model=ResearchTelemetrySchema)
async def get_telemetry():
    snap = collect_telemetry()
    return ResearchTelemetrySchema(**snap.to_dict())


@router.post("/tracking", response_model=StrategicTrackingSchema)
async def strategic_tracking(body: dict):
    report = track(body.get("metrics", {}))
    return StrategicTrackingSchema(**report.to_dict())


@router.post("/governance", response_model=RecursiveGovernanceSchema)
async def governance_assessment(body: dict):
    report = govern(
        max_depth_in_use=int(body.get("max_depth_in_use", 0)),
        active_campaign_count=int(body.get("active_campaign_count", 0)),
        falsification_rate=float(body.get("falsification_rate", 0.10)),
    )
    return RecursiveGovernanceSchema(**report.to_dict())


@router.post("/guardrails", response_model=ExperimentGuardrailSchema)
async def experiment_guardrails(body: dict):
    report = guard_check(
        concurrent_count=int(body.get("concurrent_count", 0)),
        avg_duration_ms=float(body.get("avg_duration_ms", 100.0)),
        current_confidence=float(body.get("current_confidence", 0.5)),
        rollback_rate=float(body.get("rollback_rate", 0.0)),
    )
    return ExperimentGuardrailSchema(**report.to_dict())


@router.post("/safety-boundary", response_model=SafetyBoundarySchema)
async def safety_boundary(body: dict):
    result = safety_check(
        confidence=float(body.get("confidence", 0.5)),
        impact_score=float(body.get("impact_score", 0.5)),
        current_generation=int(body.get("current_generation", 0)),
        is_autonomous=bool(body.get("is_autonomous", False)),
    )
    return SafetyBoundarySchema(**result.to_dict())


@router.post("/simulate", response_model=RecursiveSimReportSchema)
async def recursive_simulate(body: dict):
    global _last_sim
    if time.time() - _last_sim < _COOLDOWN:
        raise HTTPException(429, "Cooldown active.")
    _last_sim = time.time()

    report = run_recursive_sim(
        domain=body.get("domain", "intelligence"),
        initial_score=float(body.get("initial_score", 0.50)),
    )
    return RecursiveSimReportSchema(**report.to_dict())


@router.post("/simulate/evolution", response_model=EvolutionSimReportSchema)
async def evolution_simulate():
    report = run_evo_sim()
    return EvolutionSimReportSchema(**report.to_dict())
