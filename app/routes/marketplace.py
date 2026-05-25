"""
Marketplace routes — Phase 16 Cognitive Economy Layer.
Endpoints: state, registry, exchange, scarcity, priority queues,
post offer/request, run arbitrage, marketplace diagnostics.
"""
from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.economy.responses import (
    MarketplaceStateOut, RegistrySnapshotOut, ExchangeStateOut,
    ScarcityReportOut, PriorityQueueStateOut,
    MarketplaceOrderRequest, MarketplaceBuyRequest,
)
from app.services.economy import marketplace_engine    as _mkt
from app.services.economy import resource_registry     as _reg
from app.services.economy import compute_exchange      as _xchg
from app.services.economy import scarcity_evaluator    as _scar
from app.services.economy import resource_priority_manager as _prio
from app.services.economy import marketplace_diagnostics   as _diag

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/economy/marketplace", tags=["economy-marketplace"])

_COOLDOWN: Dict[str, float] = {}
_COOLDOWN_S = 30.0


def _cooldown_ok(key: str) -> bool:
    return (time.time() - _COOLDOWN.get(key, 0)) >= _COOLDOWN_S


def _set_cooldown(key: str) -> None:
    _COOLDOWN[key] = time.time()


# ── GET endpoints ─────────────────────────────────────────────────────────────

@router.get("/state", response_model=MarketplaceStateOut)
async def marketplace_state(db: AsyncSession = Depends(get_db)):
    state = _mkt.state()

    from app.models.economy.economic_models import ResourceTransaction
    txn = ResourceTransaction(
        txn_id=f"txn_{uuid.uuid4().hex[:12]}",
        from_agent="marketplace", to_agent="system",
        resource_type="all", quantity=state.total_volume,
        price=0.0, market_price=0.0,
        txn_type="snapshot", status="completed",
        metadata_={"market_health": state.market_health},
    )
    db.add(txn)
    await db.commit()

    logger.info("[Marketplace] state requested health=%.3f volume=%.1f",
                state.market_health, state.total_volume)
    return state.to_dict()


@router.get("/registry", response_model=RegistrySnapshotOut)
async def registry_snapshot():
    snap = _reg.snapshot()
    logger.info("[Marketplace] registry snapshot resources=%d health=%.3f",
                snap.total_resources, snap.overall_health)
    return snap.to_dict()


@router.get("/exchange", response_model=ExchangeStateOut)
async def exchange_state():
    state = _xchg.state()
    return state.to_dict()


@router.get("/scarcity", response_model=ScarcityReportOut)
async def scarcity_report():
    reg   = _reg.snapshot()
    supply: Dict[str, float] = {}
    demand: Dict[str, float] = {}
    for rt, data in reg.by_type.items():
        supply[rt] = data.get("available", 0.0)
        demand[rt] = data.get("capacity", 0.0) - data.get("available", 0.0)
    report = _scar.evaluate(supply, demand)
    return report.to_dict()


@router.get("/priority-queues", response_model=PriorityQueueStateOut)
async def priority_queue_state():
    state = _prio.state()
    return state.to_dict()


@router.get("/diagnostics")
async def diagnostics():
    mkt_state = _mkt.state().to_dict()
    report    = _diag.diagnose(mkt_state)
    return report.to_dict()


# ── POST endpoints ────────────────────────────────────────────────────────────

@router.post("/offer")
async def post_offer(
    payload: MarketplaceOrderRequest,
    db: AsyncSession = Depends(get_db),
):
    key = f"offer_{payload.provider}_{payload.resource_type}"
    if not _cooldown_ok(key):
        remaining = int(_COOLDOWN_S - (time.time() - _COOLDOWN.get(key, 0)))
        return JSONResponse(status_code=429,
                            content={"detail": f"Cooldown active. Retry in {remaining}s."})
    _set_cooldown(key)

    offer_id = await _mkt.get_marketplace().post_offer(
        resource_type=payload.resource_type,
        quantity=payload.quantity,
        price=payload.price,
        provider=payload.provider,
        tier=payload.tier,
    )

    from app.models.economy.resource_models import ResourceRegistryRecord
    rec = ResourceRegistryRecord(
        resource_id=offer_id,
        resource_type=payload.resource_type,
        capacity=payload.quantity,
        available=payload.quantity,
        reserved=0.0,
        owner=payload.provider,
        tier=payload.tier,
        scarcity_index=0.0,
        metadata_={"price": payload.price},
    )
    db.add(rec)
    await db.commit()

    return {"offer_id": offer_id, "status": "posted"}


@router.post("/request")
async def post_request(
    payload: MarketplaceBuyRequest,
    db: AsyncSession = Depends(get_db),
):
    trades = await _mkt.get_marketplace().post_request(
        resource_type=payload.resource_type,
        quantity=payload.quantity,
        max_price=payload.max_price,
        requester=payload.requester,
        priority=payload.priority,
        strategic_value=payload.strategic_value,
    )

    for t in trades:
        from app.models.economy.economic_models import ResourceTransaction
        txn = ResourceTransaction(
            txn_id=t.trade_id,
            from_agent=t.provider,
            to_agent=t.requester,
            resource_type=t.resource_type,
            quantity=t.quantity,
            price=t.price,
            market_price=t.price,
            txn_type="trade",
            status="completed",
            metadata_=None,
        )
        db.add(txn)
    await db.commit()

    return {"trades_executed": len(trades),
            "trades": [t.to_dict() for t in trades]}


@router.post("/arbitrage")
async def run_arbitrage(db: AsyncSession = Depends(get_db)):
    if not _cooldown_ok("arbitrage"):
        remaining = int(_COOLDOWN_S - (time.time() - _COOLDOWN.get("arbitrage", 0)))
        return JSONResponse(status_code=429,
                            content={"detail": f"Cooldown active. Retry in {remaining}s."})
    _set_cooldown("arbitrage")
    count = await _mkt.get_marketplace().run_arbitrage()
    return {"arbitrage_trades": count}
