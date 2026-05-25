"""Routes for Phase 17 — Experimentation Campaign Management."""
from __future__ import annotations
import time
from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from app.database import get_session
from app.models.research.experimentation_models import ExperimentCampaignRecord, ExperimentRecord
from app.schemas.research.responses import (
    CampaignPlanSchema,
    ExperimentResultSchema,
    AdaptationDecisionSchema,
    RecoveryActionSchema,
    ExperimentationDiagnosticsSchema,
    MemoryEntrySchema,
)
from app.services.research.experimentation_orchestrator import plan_campaign
from app.services.research.distributed_experiment_runner import run_experiment_async
from app.services.research.adaptive_experiment_engine import adapt
from app.services.research.rollback_recovery_engine import plan_recovery
from app.services.research.autonomous_campaign_manager import get_manager
from app.services.research.experiment_priority_manager import get_priority_manager
from app.services.research.experimentation_memory_engine import get_memory_engine
from app.services.research.experimentation_diagnostics import diagnose

router = APIRouter(prefix="/research/experiments", tags=["research-experiments"])

_last_campaign = 0.0
_last_run = 0.0
_COOLDOWN = 10.0


@router.post("/campaigns/plan", response_model=CampaignPlanSchema)
async def plan_new_campaign(body: dict):
    global _last_campaign
    if time.time() - _last_campaign < _COOLDOWN:
        raise HTTPException(429, "Cooldown active.")
    _last_campaign = time.time()

    plan = plan_campaign(
        hypothesis_id=body.get("hypothesis_id", ""),
        hypothesis_statement=body.get("hypothesis_statement", ""),
        strategy=body.get("strategy", "sequential"),
        variables=body.get("variables"),
        priority=float(body.get("priority", 0.50)),
    )

    manager = get_manager()
    await manager.register(plan.campaign_id, plan.hypothesis_id)
    pq = get_priority_manager()
    for slot in plan.experiment_slots:
        pq.enqueue(slot["experiment_id"], plan.campaign_id, plan.hypothesis_id, priority=plan.priority)

    async with get_session() as session:
        rec = ExperimentCampaignRecord(
            campaign_id=plan.campaign_id,
            hypothesis_id=plan.hypothesis_id,
            name=plan.name,
            strategy=plan.strategy,
            status="active",
            experiments_run=0,
            success_count=0,
            failure_count=0,
            priority=plan.priority,
            findings={},
            metadata_={},
        )
        session.add(rec)
        await session.commit()

    return CampaignPlanSchema(**plan.to_dict())


@router.post("/run", response_model=ExperimentResultSchema)
async def run_single_experiment(body: dict):
    global _last_run
    if time.time() - _last_run < _COOLDOWN:
        raise HTTPException(429, "Cooldown active.")
    _last_run = time.time()

    result = await run_experiment_async(
        experiment_id=body.get("experiment_id", ""),
        campaign_id=body.get("campaign_id", ""),
        hypothesis_id=body.get("hypothesis_id", ""),
        variables=body.get("variables", {}),
        conditions=body.get("conditions", {}),
        worker_id=body.get("worker_id"),
    )

    manager = get_manager()
    await manager.record_result(result.campaign_id, result.outcome)

    mem = get_memory_engine()
    await mem.archive(
        source_type="experiment",
        source_id=result.experiment_id,
        domain=body.get("domain", "unknown"),
        summary=f"Experiment {result.outcome} with confidence {result.confidence:.2f}",
        outcome=result.outcome,
        confidence=result.confidence,
        impact_score=result.confidence,
        tags=["experiment", result.outcome],
        payload=result.result_data,
    )

    async with get_session() as session:
        rec = ExperimentRecord(
            experiment_id=result.experiment_id,
            campaign_id=result.campaign_id,
            hypothesis_id=result.hypothesis_id,
            name=f"Experiment {result.experiment_id[:8]}",
            variables=result.result_data.get("variables_tested", {}),
            conditions=result.result_data.get("conditions", {}),
            outcome=result.outcome,
            result_data=result.result_data,
            confidence=result.confidence,
            duration_ms=result.duration_ms,
            worker_id=result.worker_id,
            rollback_state=result.rollback_state,
            metadata_={},
        )
        session.add(rec)
        await session.commit()

    return ExperimentResultSchema(**result.to_dict())


@router.post("/adapt", response_model=AdaptationDecisionSchema)
async def adapt_experiment(body: dict):
    decision = adapt(
        experiments_run=int(body.get("experiments_run", 1)),
        success_count=int(body.get("success_count", 0)),
        failure_count=int(body.get("failure_count", 0)),
        current_confidence=float(body.get("current_confidence", 0.5)),
        variables=body.get("variables", []),
        variable_index=int(body.get("variable_index", 0)),
    )
    return AdaptationDecisionSchema(**decision.to_dict())


@router.post("/recover", response_model=RecoveryActionSchema)
async def recover_experiment(body: dict):
    action = plan_recovery(
        experiment_id=body.get("experiment_id", ""),
        rollback_state=body.get("rollback_state", {}),
        outcome=body.get("outcome", "failure"),
    )
    return RecoveryActionSchema(**action.to_dict())


@router.get("/campaigns", response_model=list[dict])
async def list_campaigns(limit: int = 20):
    async with get_session() as session:
        result = await session.execute(select(ExperimentCampaignRecord).limit(limit))
        recs = result.scalars().all()
    return [
        {
            "campaign_id": r.campaign_id, "hypothesis_id": r.hypothesis_id,
            "name": r.name, "strategy": r.strategy, "status": r.status,
            "experiments_run": r.experiments_run, "success_count": r.success_count,
            "failure_count": r.failure_count, "priority": r.priority,
        }
        for r in recs
    ]


@router.get("/queue", response_model=dict)
async def get_experiment_queue():
    snap = get_priority_manager().snapshot()
    return snap.to_dict()


@router.get("/memory", response_model=dict)
async def get_memory_state():
    return get_memory_engine().state()


@router.get("/diagnostics", response_model=ExperimentationDiagnosticsSchema)
async def get_diagnostics():
    async with get_session() as session:
        camp_result = await session.execute(select(ExperimentCampaignRecord).limit(100))
        exp_result  = await session.execute(select(ExperimentRecord).limit(500))
        campaigns = [
            {"campaign_id": r.campaign_id, "status": r.status, "experiments_run": r.experiments_run}
            for r in camp_result.scalars().all()
        ]
        experiments = [
            {"experiment_id": r.experiment_id, "outcome": r.outcome, "confidence": r.confidence}
            for r in exp_result.scalars().all()
        ]
    report = diagnose(campaigns, experiments)
    return ExperimentationDiagnosticsSchema(**report.to_dict())
