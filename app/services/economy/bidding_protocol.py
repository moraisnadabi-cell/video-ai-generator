"""
Bidding Protocol — Phase 16.
Sealed-bid first-price and Vickrey (second-price) auction implementations
for internal compute resource allocation. Also supports open English auction
round simulation.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class Bid:
    bid_id:    str
    bidder_id: str
    amount:    float
    quantity:  float
    valuation: float   # private true valuation (for Vickrey)
    tier:      str = "medium"

    def to_dict(self) -> Dict[str, Any]:
        return {"bid_id": self.bid_id, "bidder_id": self.bidder_id,
                "amount": round(self.amount, 4), "quantity": round(self.quantity, 3),
                "tier": self.tier}


@dataclass
class AuctionResult:
    auction_id:   str
    protocol:     str
    resource_type: str
    winner_id:    Optional[str]
    winning_bid:  float
    clearing_price: float
    quantity_cleared: float
    all_bids:     List[Dict[str, Any]]
    surplus:      float        # winner's surplus = valuation - price
    efficiency:   float        # winning bid / highest valuation
    explanation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "auction_id":        self.auction_id,
            "protocol":          self.protocol,
            "resource_type":     self.resource_type,
            "winner_id":         self.winner_id,
            "winning_bid":       round(self.winning_bid, 4),
            "clearing_price":    round(self.clearing_price, 4),
            "quantity_cleared":  round(self.quantity_cleared, 3),
            "all_bids":          self.all_bids,
            "surplus":           round(self.surplus, 4),
            "efficiency":        round(self.efficiency, 3),
            "explanation":       self.explanation,
        }


def sealed_bid_first_price(bids: List[Bid], resource_type: str) -> AuctionResult:
    aid = f"auc_{uuid.uuid4().hex[:10]}"
    if not bids:
        return AuctionResult(auction_id=aid, protocol="sealed_bid_first_price",
                             resource_type=resource_type, winner_id=None,
                             winning_bid=0.0, clearing_price=0.0, quantity_cleared=0.0,
                             all_bids=[], surplus=0.0, efficiency=0.0,
                             explanation="No bids received.")

    winner = max(bids, key=lambda b: b.amount)
    clearing = winner.amount
    surplus  = winner.valuation - clearing
    max_val  = max(b.valuation for b in bids)
    eff      = clearing / max_val if max_val > 0 else 1.0

    return AuctionResult(
        auction_id=aid, protocol="sealed_bid_first_price",
        resource_type=resource_type, winner_id=winner.bidder_id,
        winning_bid=winner.amount, clearing_price=clearing,
        quantity_cleared=winner.quantity,
        all_bids=[b.to_dict() for b in sorted(bids, key=lambda b: -b.amount)],
        surplus=surplus, efficiency=eff,
        explanation=(f"Winner: {winner.bidder_id} at bid={clearing:.4f}. "
                     f"Surplus={surplus:.4f}. Efficiency={eff:.3f}."),
    )


def vickrey_second_price(bids: List[Bid], resource_type: str) -> AuctionResult:
    aid = f"auc_{uuid.uuid4().hex[:10]}"
    if not bids:
        return AuctionResult(auction_id=aid, protocol="vickrey_second_price",
                             resource_type=resource_type, winner_id=None,
                             winning_bid=0.0, clearing_price=0.0, quantity_cleared=0.0,
                             all_bids=[], surplus=0.0, efficiency=0.0,
                             explanation="No bids received.")

    sorted_bids = sorted(bids, key=lambda b: -b.amount)
    winner      = sorted_bids[0]
    second_bid  = sorted_bids[1].amount if len(sorted_bids) > 1 else 0.0
    clearing    = second_bid   # Vickrey: pay the second-highest bid
    surplus     = winner.valuation - clearing
    max_val     = max(b.valuation for b in bids)
    eff         = winner.amount / max_val if max_val > 0 else 1.0

    return AuctionResult(
        auction_id=aid, protocol="vickrey_second_price",
        resource_type=resource_type, winner_id=winner.bidder_id,
        winning_bid=winner.amount, clearing_price=clearing,
        quantity_cleared=winner.quantity,
        all_bids=[b.to_dict() for b in sorted_bids],
        surplus=surplus, efficiency=eff,
        explanation=(f"Winner: {winner.bidder_id} pays second-price={clearing:.4f} "
                     f"(bid={winner.amount:.4f}). Surplus={surplus:.4f}."),
    )


def english_open_auction(
    initial_bids: List[Bid],
    resource_type: str,
    rounds: int = 3,
    increment: float = 0.05,
) -> AuctionResult:
    """Simulates open ascending-bid auction over N rounds."""
    aid = f"auc_{uuid.uuid4().hex[:10]}"
    if not initial_bids:
        return AuctionResult(auction_id=aid, protocol="english_open",
                             resource_type=resource_type, winner_id=None,
                             winning_bid=0.0, clearing_price=0.0, quantity_cleared=0.0,
                             all_bids=[], surplus=0.0, efficiency=0.0,
                             explanation="No bids received.")

    current_bids = list(initial_bids)
    current_price = min(b.amount for b in current_bids)

    for _ in range(rounds):
        # Agents above reserve increase bid; agents below drop out
        new_bids = []
        for b in current_bids:
            if b.valuation > current_price + increment:
                new_bid = Bid(bid_id=b.bid_id, bidder_id=b.bidder_id,
                              amount=min(b.valuation, b.amount + increment),
                              quantity=b.quantity, valuation=b.valuation, tier=b.tier)
                new_bids.append(new_bid)
        if not new_bids:
            break
        current_bids = new_bids
        current_price += increment

    return sealed_bid_first_price(current_bids, resource_type)


def run_auction(
    bids:          List[Dict[str, Any]],
    resource_type: str,
    protocol:      str = "sealed_bid_first_price",
) -> AuctionResult:
    bid_objs = [
        Bid(bid_id=f"bid_{uuid.uuid4().hex[:8]}",
            bidder_id=b.get("bidder_id", "unknown"),
            amount=float(b.get("amount", 0.0)),
            quantity=float(b.get("quantity", 1.0)),
            valuation=float(b.get("valuation", b.get("amount", 0.0))),
            tier=b.get("tier", "medium"))
        for b in bids
    ]
    if protocol == "vickrey_second_price":
        return vickrey_second_price(bid_objs, resource_type)
    if protocol == "english_open":
        return english_open_auction(bid_objs, resource_type)
    return sealed_bid_first_price(bid_objs, resource_type)
