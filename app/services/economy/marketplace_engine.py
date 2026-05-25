"""
Resource Marketplace Engine — Phase 16.
Top-level marketplace coordinator: registers offers, dispatches requests,
runs periodic arbitrage, applies dynamic pricing and scarcity management,
and returns a unified MarketplaceState.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_BASE_PRICES: Dict[str, float] = {
    "cpu":        1.00,
    "memory":     0.50,
    "attention":  2.00,
    "bandwidth":  0.30,
    "inference":  3.00,
    "storage":    0.10,
    "gpu":        5.00,
}
_SCARCITY_PREMIUM = 0.50   # +50% at full scarcity
_MAX_HISTORY      = 200
_OFFER_TTL        = 300.0  # seconds


@dataclass
class ResourceOffer:
    offer_id:       str
    resource_type:  str
    quantity:       float
    price_per_unit: float
    provider:       str
    tier:           str   = "standard"
    created_at:     float = field(default_factory=time.time)

    def is_expired(self) -> bool:
        return (time.time() - self.created_at) > _OFFER_TTL


@dataclass
class ResourceRequest:
    request_id:      str
    resource_type:   str
    quantity:        float
    max_price:       float
    requester:       str
    priority:        float = 0.50
    strategic_value: float = 0.50


@dataclass
class TradeRecord:
    trade_id:      str
    resource_type: str
    quantity:      float
    price:         float
    provider:      str
    requester:     str
    ts:            float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trade_id":      self.trade_id,
            "resource_type": self.resource_type,
            "quantity":      round(self.quantity, 3),
            "price":         round(self.price, 4),
            "provider":      self.provider,
            "requester":     self.requester,
            "ts":            self.ts,
        }


@dataclass
class MarketplaceState:
    state_id:       str
    total_offers:   int
    total_requests: int
    active_trades:  int
    total_volume:   float
    prices:         Dict[str, float]
    scarcity_index: Dict[str, float]
    supply_demand:  Dict[str, Dict[str, float]]
    recent_trades:  List[Dict[str, Any]]
    market_health:  float
    arbitrage_ops:  int
    explanation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state_id":       self.state_id,
            "total_offers":   self.total_offers,
            "total_requests": self.total_requests,
            "active_trades":  self.active_trades,
            "total_volume":   round(self.total_volume, 3),
            "prices":         {k: round(v, 4) for k, v in self.prices.items()},
            "scarcity_index": {k: round(v, 3) for k, v in self.scarcity_index.items()},
            "supply_demand":  self.supply_demand,
            "recent_trades":  self.recent_trades,
            "market_health":  round(self.market_health, 3),
            "arbitrage_ops":  self.arbitrage_ops,
            "explanation":    self.explanation,
        }


class ResourceMarketplaceEngine:
    def __init__(self) -> None:
        self._offers:    Dict[str, ResourceOffer]  = {}
        self._requests:  Dict[str, ResourceRequest] = {}
        self._trades:    List[TradeRecord] = []
        self._prices:    Dict[str, float]  = dict(_BASE_PRICES)
        self._volume:    float = 0.0
        self._arb_count: int   = 0
        self._lock = asyncio.Lock()

    # ── Internals ─────────────────────────────────────────────────────────────

    def _clean_expired(self) -> None:
        for k in [k for k, o in self._offers.items() if o.is_expired()]:
            del self._offers[k]

    def _scarcity(self, rtype: str) -> float:
        supply = sum(o.quantity for o in self._offers.values() if o.resource_type == rtype)
        demand = sum(r.quantity for r in self._requests.values() if r.resource_type == rtype)
        if supply <= 0 and demand <= 0:
            return 0.0
        if supply <= 0:
            return 1.0
        return min(1.0, demand / (supply + demand * 0.01))

    def _update_price(self, rtype: str) -> None:
        base    = _BASE_PRICES.get(rtype, 1.0)
        current = self._prices.get(rtype, base)
        target  = base * (1 + self._scarcity(rtype) * _SCARCITY_PREMIUM)
        self._prices[rtype] = round(current * 0.7 + target * 0.3, 4)

    def _match(self) -> List[TradeRecord]:
        new_trades: List[TradeRecord] = []
        for req_id, req in list(self._requests.items()):
            candidates = [
                o for o in self._offers.values()
                if o.resource_type == req.resource_type
                and o.price_per_unit <= req.max_price
                and o.quantity >= req.quantity
                and not o.is_expired()
            ]
            if not candidates:
                continue
            best = min(candidates, key=lambda o: o.price_per_unit)
            t = TradeRecord(
                trade_id=f"mkt_{uuid.uuid4().hex[:10]}",
                resource_type=req.resource_type,
                quantity=req.quantity,
                price=best.price_per_unit,
                provider=best.provider,
                requester=req.requester,
            )
            new_trades.append(t)
            best.quantity -= req.quantity
            self._volume += req.quantity * best.price_per_unit
            if best.quantity <= 0:
                del self._offers[best.offer_id]
            del self._requests[req_id]
        return new_trades

    def _record_trades(self, trades: List[TradeRecord]) -> None:
        self._trades.extend(trades)
        if len(self._trades) > _MAX_HISTORY:
            self._trades = self._trades[-_MAX_HISTORY:]

    # ── Public API ────────────────────────────────────────────────────────────

    async def post_offer(self, resource_type: str, quantity: float, price: float,
                         provider: str, tier: str = "standard") -> str:
        offer = ResourceOffer(
            offer_id=f"off_{uuid.uuid4().hex[:10]}",
            resource_type=resource_type,
            quantity=quantity,
            price_per_unit=price,
            provider=provider,
            tier=tier,
        )
        async with self._lock:
            self._offers[offer.offer_id] = offer
            self._update_price(resource_type)
            logger.debug("[Marketplace] offer posted %s qty=%.1f price=%.4f", resource_type, quantity, price)
            return offer.offer_id

    async def post_request(self, resource_type: str, quantity: float, max_price: float,
                           requester: str, priority: float = 0.5,
                           strategic_value: float = 0.5) -> List[TradeRecord]:
        req = ResourceRequest(
            request_id=f"req_{uuid.uuid4().hex[:10]}",
            resource_type=resource_type,
            quantity=quantity,
            max_price=max_price,
            requester=requester,
            priority=priority,
            strategic_value=strategic_value,
        )
        async with self._lock:
            self._requests[req.request_id] = req
            self._update_price(resource_type)
            trades = self._match()
            self._record_trades(trades)
            return trades

    async def run_arbitrage(self) -> int:
        async with self._lock:
            self._clean_expired()
            trades = self._match()
            self._arb_count += len(trades)
            self._record_trades(trades)
            return len(trades)

    def state(self) -> MarketplaceState:
        rtypes = set(_BASE_PRICES.keys())
        sd: Dict[str, Dict[str, float]] = {}
        for rt in rtypes:
            sd[rt] = {
                "supply": round(sum(o.quantity for o in self._offers.values() if o.resource_type == rt), 3),
                "demand": round(sum(r.quantity for r in self._requests.values() if r.resource_type == rt), 3),
            }
        # Health: penalise types with zero supply but positive demand
        unmet = sum(1 for rt in rtypes if sd[rt]["demand"] > 0 and sd[rt]["supply"] == 0)
        health = max(0.0, 1.0 - unmet * 0.12)

        notes = []
        if unmet:
            notes.append(f"{unmet} resource type(s) have unmet demand.")
        if self._volume > 500:
            notes.append("High-volume market activity.")
        if not notes:
            notes.append("Market healthy — supply meets demand.")

        return MarketplaceState(
            state_id=f"mkt_{int(time.time())}",
            total_offers=len(self._offers),
            total_requests=len(self._requests),
            active_trades=len(self._trades),
            total_volume=self._volume,
            prices=dict(self._prices),
            scarcity_index={rt: self._scarcity(rt) for rt in rtypes},
            supply_demand=sd,
            recent_trades=[t.to_dict() for t in self._trades[-10:]],
            market_health=health,
            arbitrage_ops=self._arb_count,
            explanation=" ".join(notes),
        )


_engine: Optional[ResourceMarketplaceEngine] = None


def get_marketplace() -> ResourceMarketplaceEngine:
    global _engine
    if _engine is None:
        _engine = ResourceMarketplaceEngine()
    return _engine


def state() -> MarketplaceState:
    return get_marketplace().state()
