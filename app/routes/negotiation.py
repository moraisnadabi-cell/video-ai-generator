"""
Negotiation routes — Phase 16 Cognitive Economy Layer.
Endpoints: run negotiation, batch negotiate, auction, incentives,
conflict resolution, cooperation analysis, memory/analytics.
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
    NegotiationBatchOut, AuctionResultOut, IncentiveSummaryOut,
    ResolutionReportOut, NegotiateRequest, BatchNegotiateRequest,
    AuctionRequest,
)
from app.services.economy import negotiation_engine        as _neg
from app.services.economy import bidding_protocol          as _bp
from app.services.economy import incentive_manager         as _inc
from app.services.economy import conflict_resolver         as _cr
from app.services.economy import cooperative_sharing_engine as _cse
from app.services.economy import negotiation_analytics     as _nan
from app.services.economy import negotiation_memory        as _nm

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/economy/negotiations", tags=["economy-negotiation"])

_COOLDOWN: Dict[str, float] = {}
_COOLDOWN_S = 20.0


def _cooldown_ok(key: str) -> bool:
    return (time.time() - _COOLDOWN.get(key, 0)) >= _COOLDOWN_S


def _set_cd(key: str) -> None:
    _COOLDOWN[key] = time.time()


# ── GET endpoints ─────────────────────────────────────────────────────────────

@router.get("/memory")
async def negotiation_memory():
    return {"recent": _nm.get_store().recent(20),
            "patterns": [p.to_dict() for p in _nm.get_store().patterns()]}


@router.get("/analytics")
async def negotiation_analytics():
    records = _nm.get_store().recent(200)
    report  = _nan.analyse(records)
    return report.to_dict()


@router.get("/incentives", response_model=IncentiveSummaryOut)
async def incentive_summary():
    return _inc.summary().to_dict()


# ── POST endpoints ────────────────────────────────────────────────────────────

@router.post("/run", response_model=NegotiationBatchOut)
async def run_negotiation(
    payload: NegotiateRequest,
    db: AsyncSession = Depends(get_db),
):
    outcome = _neg.negotiate(
        initiator=payload.initiator,
        parties=payload.parties,
        resource_type=payload.resource_type,
        requested_qty=payload.requested_qty,
        bids=payload.bids,
        available=payload.available,
    )

    from app.models.economy.negotiation_models import NegotiationRecord
    rec = NegotiationRecord(
        negotiation_id=outcome.negotiation_id,
        initiator=outcome.initiator,
        parties=outcome.parties,
        resource_type=outcome.resource_type,
        requested_qty=outcome.requested_qty,
        agreed_qty=outcome.agreed_qty,
        agreed_price=outcome.agreed_price,
        outcome=outcome.outcome,
        rounds=outcome.rounds,
        duration_ms=outcome.duration_ms,
        protocol=outcome.protocol,
        conflict_flags=outcome.conflict_flags,
        metadata_=None,
    )
    db.add(rec)
    await db.commit()

    # Apply incentive
    if outcome.outcome == "success" and outcome.agreed_qty:
        await _inc.get_manager().reward_cooperative(outcome.initiator)
    elif outcome.outcome in ("failed", "timeout"):
        await _inc.get_manager().penalize_timeout(outcome.initiator)

    batch = _neg.NegotiationBatch(
        batch_id=f"single_{uuid.uuid4().hex[:8]}",
        outcomes=[outcome],
        success_count=1 if outcome.outcome == "success" else 0,
        fail_count=0 if outcome.outcome == "success" else 1,
        patterns=[p.to_dict() for p in _nm.get_store().patterns()],
        explanation=outcome.explanation,
    )
    return batch.to_dict()


@router.post("/batch", response_model=NegotiationBatchOut)
async def batch_negotiate(
    payload: BatchNegotiateRequest,
    db: AsyncSession = Depends(get_db),
):
    key = "batch_neg"
    if not _cooldown_ok(key):
        remaining = int(_COOLDOWN_S - (time.time() - _COOLDOWN.get(key, 0)))
        return JSONResponse(status_code=429,
                            content={"detail": f"Cooldown active. Retry in {remaining}s."})
    _set_cd(key)

    batch = _neg.run_batch(payload.negotiations, payload.available_by_type)

    for o in batch.outcomes:
        from app.models.economy.negotiation_models import NegotiationRecord
        rec = NegotiationRecord(
            negotiation_id=o.negotiation_id,
            initiator=o.initiator,
            parties=o.parties,
            resource_type=o.resource_type,
            requested_qty=o.requested_qty,
            agreed_qty=o.agreed_qty,
            agreed_price=o.agreed_price,
            outcome=o.outcome,
            rounds=o.rounds,
            duration_ms=o.duration_ms,
            protocol=o.protocol,
            conflict_flags=o.conflict_flags,
            metadata_=None,
        )
        db.add(rec)
    await db.commit()

    return batch.to_dict()


@router.post("/auction", response_model=AuctionResultOut)
async def run_auction(payload: AuctionRequest):
    result = _bp.run_auction(payload.bids, payload.resource_type, payload.protocol)
    return result.to_dict()


@router.post("/conflict-resolve", response_model=ResolutionReportOut)
async def resolve_conflicts(payload: dict):
    requests          = payload.get("requests", [])
    available_by_type = payload.get("available_by_type", {})
    strategy          = payload.get("strategy", "hybrid")
    report = _cr.resolve(requests, available_by_type, strategy)
    return report.to_dict()


@router.post("/cooperation")
async def cooperation_analysis(payload: dict):
    agent_allocations = payload.get("agent_allocations", [])
    needy_agents      = payload.get("needy_agents", [])
    result = _cse.find_opportunities(agent_allocations, needy_agents)
    return result.to_dict()
