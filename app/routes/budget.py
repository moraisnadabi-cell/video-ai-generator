"""
Budget routes — Phase 16 Cognitive Economy Layer.
Endpoints: budget snapshot, allocate, spend, run cycle, ROI, balance, governance.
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
    BudgetCycleResultOut, ROIReportOut, BalanceReportOut,
    GovernanceAssessmentOut, AllocateBudgetRequest, BudgetCycleRequest,
)
from app.services.economy import cognitive_budget_engine as _bud
from app.services.economy import roi_evaluator           as _roi
from app.services.economy import budget_balancer         as _bal
from app.services.economy import governance_engine       as _gov
from app.services.economy import economy_simulation_suite as _sim

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/economy/budgets", tags=["economy-budget"])

_COOLDOWN: Dict[str, float] = {}
_COOLDOWN_S = 30.0


def _cooldown_ok(key: str) -> bool:
    return (time.time() - _COOLDOWN.get(key, 0)) >= _COOLDOWN_S


def _set_cd(key: str) -> None:
    _COOLDOWN[key] = time.time()


# ── GET endpoints ─────────────────────────────────────────────────────────────

@router.get("/snapshot")
async def budget_snapshot():
    return _bud.get_engine().snapshot()


@router.get("/governance", response_model=GovernanceAssessmentOut)
async def governance_assessment():
    snap   = _bud.get_engine().snapshot()
    budgets = snap.get("budgets", [])
    report = _gov.assess(
        allocations=[],
        grants=[],
        budgets=budgets,
        spending_history={b["agent_id"]: [b["spent"]] for b in budgets},
        price_history={},
        negotiation_pairs=[],
        flow_volumes={},
        system_util=snap.get("total_spent", 0) / max(snap.get("total_budget", 1), 1),
    )
    return report.to_dict()


@router.get("/simulation")
async def run_simulation():
    report = _sim.run_suite()
    from app.models.economy.strategic_value_models import SimulationRecord
    return report.to_dict()


# ── POST endpoints ────────────────────────────────────────────────────────────

@router.post("/allocate")
async def allocate_budget(
    payload: AllocateBudgetRequest,
    db: AsyncSession = Depends(get_db),
):
    budget = await _bud.get_engine().allocate(
        agent_id=payload.agent_id,
        budget_type=payload.budget_type,
        amount=payload.amount,
    )

    from app.models.economy.economic_models import BudgetSnapshot
    snap = BudgetSnapshot(
        snapshot_id=f"bsnap_{uuid.uuid4().hex[:10]}",
        agent_id=budget.agent_id,
        budget_type=budget.budget_type,
        allocated=budget.allocated,
        spent=budget.spent,
        remaining=budget.remaining,
        utilization=budget.utilization,
        efficiency=1.0,
        metadata_=None,
    )
    db.add(snap)
    await db.commit()

    return budget.to_dict()


@router.post("/spend")
async def spend_budget(payload: dict):
    agent_id    = payload.get("agent_id", "unknown")
    amount      = float(payload.get("amount", 0.0))
    budget_type = payload.get("budget_type", "compute")
    success = await _bud.get_engine().spend(agent_id, amount, budget_type)
    return {"success": success, "agent_id": agent_id, "amount_spent": amount}


@router.post("/cycle", response_model=BudgetCycleResultOut)
async def run_budget_cycle(
    payload: BudgetCycleRequest,
    db: AsyncSession = Depends(get_db),
):
    key = "budget_cycle"
    if not _cooldown_ok(key):
        remaining = int(_COOLDOWN_S - (time.time() - _COOLDOWN.get(key, 0)))
        return JSONResponse(status_code=429,
                            content={"detail": f"Cooldown active. Retry in {remaining}s."})
    _set_cd(key)

    result = _bud.run_cycle(payload.investments, payload.opp_options)

    snap = _bud.get_engine().snapshot()
    for b in snap.get("budgets", []):
        from app.models.economy.economic_models import BudgetSnapshot
        rec = BudgetSnapshot(
            snapshot_id=f"bsnap_{uuid.uuid4().hex[:10]}",
            agent_id=b["agent_id"],
            budget_type=b["budget_type"],
            allocated=b["allocated"],
            spent=b["spent"],
            remaining=b["remaining"],
            utilization=b["utilization"],
            efficiency=1.0,
            metadata_=None,
        )
        db.add(rec)
    await db.commit()

    return result.to_dict()


@router.post("/roi", response_model=ROIReportOut)
async def evaluate_roi(payload: dict):
    investments = payload.get("investments", [])
    report = _roi.evaluate(investments)
    return report.to_dict()


@router.post("/balance", response_model=BalanceReportOut)
async def balance_budgets(payload: dict):
    key = "balance"
    if not _cooldown_ok(key):
        remaining = int(_COOLDOWN_S - (time.time() - _COOLDOWN.get(key, 0)))
        return JSONResponse(status_code=429,
                            content={"detail": f"Cooldown active. Retry in {remaining}s."})
    _set_cd(key)

    snap     = _bud.get_engine().snapshot()
    budgets  = payload.get("budgets", snap.get("budgets", []))
    total_pool = float(payload.get("total_pool", 0.0))
    report   = _bal.balance(budgets, total_pool)
    return report.to_dict()
