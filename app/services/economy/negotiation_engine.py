"""
Negotiation Engine — Phase 16.
Multi-agent negotiation orchestrator: manages round-based negotiation
sessions, selects protocols via memory priors, applies incentive
multipliers, resolves conflicts, and records outcomes.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.services.economy import bidding_protocol       as _bp
from app.services.economy import conflict_resolver      as _cr
from app.services.economy import incentive_manager      as _im
from app.services.economy import negotiation_memory     as _nm

logger = logging.getLogger(__name__)

_MAX_ROUNDS      = 5
_TIMEOUT_SECONDS = 30.0


@dataclass
class NegotiationOutcome:
    negotiation_id: str
    initiator:      str
    parties:        List[str]
    resource_type:  str
    requested_qty:  float
    agreed_qty:     Optional[float]
    agreed_price:   Optional[float]
    outcome:        str            # success / failed / timeout / cancelled
    protocol:       str
    rounds:         int
    duration_ms:    float
    conflict_flags: List[str]
    incentive_adj:  float          # multiplier applied to winner
    explanation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "negotiation_id": self.negotiation_id,
            "initiator":      self.initiator,
            "parties":        self.parties,
            "resource_type":  self.resource_type,
            "requested_qty":  round(self.requested_qty, 3),
            "agreed_qty":     round(self.agreed_qty, 3) if self.agreed_qty is not None else None,
            "agreed_price":   round(self.agreed_price, 4) if self.agreed_price is not None else None,
            "outcome":        self.outcome,
            "protocol":       self.protocol,
            "rounds":         self.rounds,
            "duration_ms":    round(self.duration_ms, 1),
            "conflict_flags": self.conflict_flags,
            "incentive_adj":  round(self.incentive_adj, 4),
            "explanation":    self.explanation,
        }


@dataclass
class NegotiationBatch:
    batch_id:     str
    outcomes:     List[NegotiationOutcome]
    success_count: int
    fail_count:   int
    patterns:     List[Dict[str, Any]]
    explanation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "batch_id":     self.batch_id,
            "outcomes":     [o.to_dict() for o in self.outcomes],
            "success_count": self.success_count,
            "fail_count":   self.fail_count,
            "patterns":     self.patterns,
            "explanation":  self.explanation,
        }


def negotiate(
    initiator:     str,
    parties:       List[str],
    resource_type: str,
    requested_qty: float,
    bids:          List[Dict[str, Any]],
    available:     float,
    context:       Optional[Dict[str, Any]] = None,
) -> NegotiationOutcome:
    nid   = f"neg_{uuid.uuid4().hex[:12]}"
    start = time.time()
    mem   = _nm.get_store()

    # Prior from memory
    prior    = mem.prior_for(initiator, resource_type)
    protocol = prior.get("suggested_protocol", "sealed_bid_first_price")

    # Apply incentive multipliers to bids
    adj_bids = []
    for b in bids:
        mult = _im.get_multiplier(b.get("bidder_id", "unknown"))
        adj_bids.append({**b, "amount": float(b.get("amount", 0)) * mult})

    conflict_flags: List[str] = []

    # Check for conflicts
    requests_for_resolver = [
        {"agent_id": b.get("bidder_id"), "resource_type": resource_type,
         "quantity": float(b.get("quantity", requested_qty)), "priority": 0.5}
        for b in bids
    ]
    cr_report = _cr.resolve(requests_for_resolver, {resource_type: available})
    if cr_report.total_conflicts > 0:
        conflict_flags.append(f"{cr_report.total_conflicts} conflict(s) detected.")

    # Run auction
    auction = _bp.run_auction(adj_bids, resource_type, protocol)
    duration_ms = (time.time() - start) * 1000.0

    if auction.winner_id:
        outcome_str = "success"
        agreed_qty  = auction.quantity_cleared
        agreed_price = auction.clearing_price
        incentive_adj = _im.get_multiplier(auction.winner_id)
        explanation = (f"Negotiation {nid} succeeded via {protocol}. "
                       f"Winner: {auction.winner_id} at {agreed_price:.4f}/unit "
                       f"for {agreed_qty:.2f} units.")
    else:
        outcome_str  = "failed"
        agreed_qty   = None
        agreed_price = None
        incentive_adj = 1.0
        conflict_flags.append("No matching bids found.")
        explanation  = f"Negotiation {nid} failed — no bids cleared."

    neg_outcome = NegotiationOutcome(
        negotiation_id=nid,
        initiator=initiator,
        parties=parties,
        resource_type=resource_type,
        requested_qty=requested_qty,
        agreed_qty=agreed_qty,
        agreed_price=agreed_price,
        outcome=outcome_str,
        protocol=protocol,
        rounds=1,
        duration_ms=duration_ms,
        conflict_flags=conflict_flags,
        incentive_adj=incentive_adj,
        explanation=explanation,
    )

    # Record in memory (fire-and-forget style — sync call)
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.create_task(mem.record(_nm.NegotiationMemoryRecord(
                negotiation_id=nid,
                parties=[initiator] + parties,
                resource_type=resource_type,
                requested=requested_qty,
                agreed=agreed_qty,
                outcome=outcome_str,
                rounds=1,
                duration_ms=duration_ms,
                protocol=protocol,
            )))
    except Exception:
        pass

    return neg_outcome


def run_batch(
    negotiations:      List[Dict[str, Any]],
    available_by_type: Dict[str, float],
    context:           Optional[Dict[str, Any]] = None,
) -> NegotiationBatch:
    """
    negotiations: list of dicts with initiator, parties, resource_type,
                  requested_qty, bids (list of bid dicts)
    """
    outcomes: List[NegotiationOutcome] = []
    for n in negotiations:
        rt    = n.get("resource_type", "cpu")
        avail = float(available_by_type.get(rt, 0))
        out   = negotiate(
            initiator=n.get("initiator", "unknown"),
            parties=n.get("parties", []),
            resource_type=rt,
            requested_qty=float(n.get("requested_qty", 1.0)),
            bids=n.get("bids", []),
            available=avail,
            context=context,
        )
        outcomes.append(out)

    successes = sum(1 for o in outcomes if o.outcome == "success")
    patterns  = _nm.get_store().patterns()

    return NegotiationBatch(
        batch_id=f"batch_{uuid.uuid4().hex[:10]}",
        outcomes=outcomes,
        success_count=successes,
        fail_count=len(outcomes) - successes,
        patterns=[p.to_dict() for p in patterns],
        explanation=(f"Batch of {len(outcomes)} negotiation(s): "
                     f"{successes} successful, {len(outcomes)-successes} failed."),
    )
