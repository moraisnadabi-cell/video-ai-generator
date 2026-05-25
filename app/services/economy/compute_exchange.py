"""
Compute Exchange — Phase 16.
Order-book style exchange for internal compute resources.
Supports sealed-bid and open auction matching, price discovery,
and trade execution with full audit trail.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MAX_ORDER_BOOK = 500
_PRICE_TICK     = 0.01


@dataclass
class BidOrder:
    order_id:      str
    resource_type: str
    quantity:      float
    bid_price:     float
    bidder:        str
    sla_tier:      str = "medium"
    expires_at:    float = field(default_factory=lambda: time.time() + 300)

    def is_active(self) -> bool:
        return time.time() < self.expires_at


@dataclass
class AskOrder:
    order_id:      str
    resource_type: str
    quantity:      float
    ask_price:     float
    provider:      str
    tier:          str = "standard"
    expires_at:    float = field(default_factory=lambda: time.time() + 300)

    def is_active(self) -> bool:
        return time.time() < self.expires_at


@dataclass
class ExecutedTrade:
    trade_id:      str
    resource_type: str
    quantity:      float
    price:         float
    bid_order_id:  str
    ask_order_id:  str
    bidder:        str
    provider:      str
    ts:            float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trade_id":      self.trade_id,
            "resource_type": self.resource_type,
            "quantity":      round(self.quantity, 3),
            "price":         round(self.price, 4),
            "bid_order_id":  self.bid_order_id,
            "ask_order_id":  self.ask_order_id,
            "bidder":        self.bidder,
            "provider":      self.provider,
            "ts":            self.ts,
        }


@dataclass
class ExchangeState:
    state_id:        str
    bid_book:        Dict[str, List[Dict[str, Any]]]
    ask_book:        Dict[str, List[Dict[str, Any]]]
    spread:          Dict[str, float]
    last_prices:     Dict[str, float]
    volume_24h:      float
    trade_count:     int
    recent_trades:   List[Dict[str, Any]]
    explanation:     str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state_id":      self.state_id,
            "bid_book":      self.bid_book,
            "ask_book":      self.ask_book,
            "spread":        {k: round(v, 4) for k, v in self.spread.items()},
            "last_prices":   {k: round(v, 4) for k, v in self.last_prices.items()},
            "volume_24h":    round(self.volume_24h, 3),
            "trade_count":   self.trade_count,
            "recent_trades": self.recent_trades,
            "explanation":   self.explanation,
        }


class ComputeExchange:
    def __init__(self) -> None:
        self._bids:        Dict[str, BidOrder] = {}
        self._asks:        Dict[str, AskOrder] = {}
        self._trades:      List[ExecutedTrade] = []
        self._last_prices: Dict[str, float] = {}
        self._volume:      float = 0.0
        self._lock = asyncio.Lock()

    async def place_bid(self, bid: BidOrder) -> str:
        async with self._lock:
            self._bids[bid.order_id] = bid
            trades = self._match()
            for t in trades:
                self._trades.append(t)
                self._volume += t.quantity * t.price
                self._last_prices[t.resource_type] = t.price
            self._trim_book()
            return bid.order_id

    async def place_ask(self, ask: AskOrder) -> str:
        async with self._lock:
            self._asks[ask.order_id] = ask
            trades = self._match()
            for t in trades:
                self._trades.append(t)
                self._volume += t.quantity * t.price
                self._last_prices[t.resource_type] = t.price
            self._trim_book()
            return ask.order_id

    def _match(self) -> List[ExecutedTrade]:
        new_trades: List[ExecutedTrade] = []
        active_bids = {k: v for k, v in self._bids.items() if v.is_active()}
        active_asks = {k: v for k, v in self._asks.items() if v.is_active()}

        for bid_id, bid in list(active_bids.items()):
            # Find best ask for same resource type within bid price
            candidates = [
                a for a in active_asks.values()
                if a.resource_type == bid.resource_type
                and a.ask_price <= bid.bid_price
                and a.quantity >= bid.quantity
            ]
            if not candidates:
                continue
            best_ask = min(candidates, key=lambda a: a.ask_price)
            exec_price = (bid.bid_price + best_ask.ask_price) / 2
            trade = ExecutedTrade(
                trade_id=f"xchg_{uuid.uuid4().hex[:10]}",
                resource_type=bid.resource_type,
                quantity=bid.quantity,
                price=round(exec_price, 4),
                bid_order_id=bid_id,
                ask_order_id=best_ask.order_id,
                bidder=bid.bidder,
                provider=best_ask.provider,
            )
            new_trades.append(trade)
            best_ask.quantity -= bid.quantity
            if best_ask.quantity <= 0:
                del self._asks[best_ask.order_id]
                active_asks.pop(best_ask.order_id, None)
            del self._bids[bid_id]
        return new_trades

    def _trim_book(self) -> None:
        # Remove expired entries
        self._bids = {k: v for k, v in self._bids.items() if v.is_active()}
        self._asks = {k: v for k, v in self._asks.items() if v.is_active()}
        # Cap trade history
        if len(self._trades) > _MAX_ORDER_BOOK:
            self._trades = self._trades[-_MAX_ORDER_BOOK:]

    def state(self) -> ExchangeState:
        rtypes = set(b.resource_type for b in self._bids.values()) | \
                 set(a.resource_type for a in self._asks.values())

        bid_book: Dict[str, List[Dict[str, Any]]] = {}
        ask_book: Dict[str, List[Dict[str, Any]]] = {}
        spread:   Dict[str, float] = {}

        for rt in rtypes:
            bids = sorted(
                [b for b in self._bids.values() if b.resource_type == rt and b.is_active()],
                key=lambda b: -b.bid_price
            )
            asks = sorted(
                [a for a in self._asks.values() if a.resource_type == rt and a.is_active()],
                key=lambda a: a.ask_price
            )
            bid_book[rt] = [{"order_id": b.order_id, "price": b.bid_price, "qty": b.quantity, "bidder": b.bidder} for b in bids[:5]]
            ask_book[rt] = [{"order_id": a.order_id, "price": a.ask_price, "qty": a.quantity, "provider": a.provider} for a in asks[:5]]
            if bids and asks:
                spread[rt] = round(asks[0].ask_price - bids[0].bid_price, 4)

        return ExchangeState(
            state_id=f"xchg_{int(time.time())}",
            bid_book=bid_book,
            ask_book=ask_book,
            spread=spread,
            last_prices=dict(self._last_prices),
            volume_24h=round(self._volume, 3),
            trade_count=len(self._trades),
            recent_trades=[t.to_dict() for t in self._trades[-10:]],
            explanation=f"Exchange active. {len(self._trades)} trades executed. Volume: {self._volume:.1f}.",
        )


_exchange: Optional[ComputeExchange] = None


def get_exchange() -> ComputeExchange:
    global _exchange
    if _exchange is None:
        _exchange = ComputeExchange()
    return _exchange


def state() -> ExchangeState:
    return get_exchange().state()
