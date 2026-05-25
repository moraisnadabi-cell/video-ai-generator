"""
Negotiation Simulator — Phase 16.
Simulates multi-agent negotiation scenarios to validate protocol settings,
stress-test bidding strategies, and produce synthetic training data.
"""
from __future__ import annotations

import logging
import random
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.services.economy import negotiation_engine as _neg

logger = logging.getLogger(__name__)


@dataclass
class SimScenario:
    scenario_id:   str
    name:          str
    agents:        int
    rounds:        int
    resource_type: str
    available:     float
    total_demand:  float
    protocol:      str


@dataclass
class SimResult:
    scenario_id:  str
    outcome:      Dict[str, Any]
    success_rate: float
    avg_agreement: float
    collisions:   int
    passed:       bool
    notes:        str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_id":  self.scenario_id,
            "outcome":      self.outcome,
            "success_rate": round(self.success_rate, 3),
            "avg_agreement": round(self.avg_agreement, 3),
            "collisions":   self.collisions,
            "passed":       self.passed,
            "notes":        self.notes,
        }


@dataclass
class NegotiationSimReport:
    sim_id:     str
    scenarios:  List[SimResult]
    passed:     int
    failed:     int
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sim_id":    self.sim_id,
            "scenarios": [s.to_dict() for s in self.scenarios],
            "passed":    self.passed,
            "failed":    self.failed,
            "explanation": self.explanation,
        }


def _make_bids(n: int, total_demand: float, available: float) -> List[Dict[str, Any]]:
    share = total_demand / max(n, 1)
    return [
        {
            "bidder_id": f"agent_{i}",
            "amount":    round(random.uniform(0.5, 1.5) * available / n, 3),
            "quantity":  round(share * random.uniform(0.8, 1.2), 3),
            "valuation": round(random.uniform(0.8, 2.0) * available / n, 3),
        }
        for i in range(n)
    ]


def run(
    n_agents:      int   = 5,
    n_rounds:      int   = 3,
    resource_type: str   = "cpu",
    available:     float = 100.0,
    demand_factor: float = 1.5,    # total_demand = available × factor
    protocols:     Optional[List[str]] = None,
    seed:          int   = 42,
) -> NegotiationSimReport:
    random.seed(seed)
    protocols = protocols or ["sealed_bid_first_price", "vickrey_second_price", "english_open"]
    total_demand = available * demand_factor
    results: List[SimResult] = []

    for proto in protocols:
        scenario_id = f"nsim_{uuid.uuid4().hex[:8]}"
        bids = _make_bids(n_agents, total_demand, available)
        batch = _neg.run_batch(
            [{
                "initiator":     "sim_coordinator",
                "parties":       [b["bidder_id"] for b in bids],
                "resource_type": resource_type,
                "requested_qty": total_demand,
                "bids":          bids,
            }],
            available_by_type={resource_type: available},
        )
        o = batch.outcomes[0] if batch.outcomes else None
        success = o.outcome == "success" if o else False
        agreement = (o.agreed_qty / max(o.requested_qty, 0.001)) if (o and o.agreed_qty) else 0.0
        collisions = len(o.conflict_flags) if o else 0
        passed = success and agreement >= 0.50

        results.append(SimResult(
            scenario_id=scenario_id,
            outcome=o.to_dict() if o else {},
            success_rate=1.0 if success else 0.0,
            avg_agreement=agreement,
            collisions=collisions,
            passed=passed,
            notes=f"Protocol={proto} agents={n_agents} demand={demand_factor:.1f}× supply.",
        ))

    passed_c = sum(1 for r in results if r.passed)
    return NegotiationSimReport(
        sim_id=f"nsim_batch_{uuid.uuid4().hex[:8]}",
        scenarios=results,
        passed=passed_c,
        failed=len(results) - passed_c,
        explanation=(f"Negotiation simulation: {len(results)} scenario(s). "
                     f"{passed_c} passed, {len(results)-passed_c} failed."),
    )
