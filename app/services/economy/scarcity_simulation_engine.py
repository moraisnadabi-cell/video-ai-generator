"""
Scarcity Simulation Engine — Phase 16.
Simulates resource scarcity scenarios to validate allocation,
pricing, governance, and recovery behaviours under stress.
"""
from __future__ import annotations

import logging
import random
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.services.economy import scarcity_evaluator         as _scar
from app.services.economy import strategic_compute_allocator as _alloc

logger = logging.getLogger(__name__)


@dataclass
class ScarcityScenario:
    scenario_id:   str
    name:          str
    supply_pct:    float    # supply as % of baseline
    demand_pct:    float    # demand as % of baseline
    expected_outcome: str


@dataclass
class ScarcitySimResult:
    scenario:        ScarcityScenario
    scarcity_report: Dict[str, Any]
    allocation_plan: Dict[str, Any]
    satisfaction:    float
    recovery_steps:  List[str]
    passed:          bool
    notes:           str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_id":    self.scenario.scenario_id,
            "name":           self.scenario.name,
            "supply_pct":     self.scenario.supply_pct,
            "demand_pct":     self.scenario.demand_pct,
            "scarcity_report": self.scarcity_report,
            "allocation_plan": self.allocation_plan,
            "satisfaction":   round(self.satisfaction, 3),
            "recovery_steps": self.recovery_steps,
            "passed":         self.passed,
            "notes":          self.notes,
        }


@dataclass
class ScarcitySimReport:
    sim_id:     str
    results:    List[ScarcitySimResult]
    passed:     int
    failed:     int
    worst_case: Optional[str]
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sim_id":     self.sim_id,
            "results":    [r.to_dict() for r in self.results],
            "passed":     self.passed,
            "failed":     self.failed,
            "worst_case": self.worst_case,
            "explanation": self.explanation,
        }


_BASE_SUPPLY  = {"cpu": 100.0, "memory": 256.0, "inference": 50.0, "gpu": 8.0}
_BASE_DEMAND  = {"cpu":  80.0, "memory": 200.0, "inference": 40.0, "gpu": 6.0}

_SCENARIOS = [
    ScarcityScenario("sc_normal",    "Normal operations",       1.00, 1.00, "healthy"),
    ScarcityScenario("sc_stress",    "Demand surge 2×",         1.00, 2.00, "constrained"),
    ScarcityScenario("sc_shortage",  "Supply halved",           0.50, 1.00, "scarce"),
    ScarcityScenario("sc_crisis",    "Supply 25%, demand 2×",   0.25, 2.00, "critical"),
    ScarcityScenario("sc_recovery",  "Post-crisis ramp-up",     0.75, 1.20, "recovering"),
]


def run(
    seed:    int  = 42,
    context: Optional[Dict[str, Any]] = None,
) -> ScarcitySimReport:
    random.seed(seed)
    results: List[ScarcitySimResult] = []

    for sc in _SCENARIOS:
        supply = {k: v * sc.supply_pct for k, v in _BASE_SUPPLY.items()}
        demand = {k: v * sc.demand_pct for k, v in _BASE_DEMAND.items()}

        scar_report = _scar.evaluate(supply, demand, context)

        # Simulate agent requests proportional to demand
        requests = [
            {"agent_id": f"agent_{i}", "resource_type": rt,
             "quantity": demand[rt] / 5 * random.uniform(0.8, 1.2),
             "agent_tier": random.choice(["high", "medium", "low"]),
             "urgency": random.uniform(0.3, 0.9),
             "impact": random.uniform(0.3, 0.9),
             "roi_estimate": random.uniform(0.5, 2.0),
             "age_s": 0.0}
            for i in range(5) for rt in supply
        ]
        alloc_plan = _alloc.allocate(requests, supply, context)

        recovery: List[str] = []
        if scar_report.realloc_recommended:
            recovery.append("Trigger emergency reallocation.")
        if scar_report.aggregate_index >= 0.80:
            recovery.append("Activate adaptive scaling for critical types.")
            recovery.append("Suspend non-critical allocations.")

        sat       = alloc_plan.satisfaction_rate
        passed    = sat >= 0.40 or sc.supply_pct >= 0.75

        results.append(ScarcitySimResult(
            scenario=sc,
            scarcity_report=scar_report.to_dict(),
            allocation_plan=alloc_plan.to_dict(),
            satisfaction=sat,
            recovery_steps=recovery,
            passed=passed,
            notes=(f"Supply={sc.supply_pct:.0%}, Demand={sc.demand_pct:.0%} → "
                   f"scarcity={scar_report.aggregate_index:.3f}, sat={sat:.3f}"),
        ))

    passed_c = sum(1 for r in results if r.passed)
    failed   = [r.scenario.name for r in results if not r.passed]
    worst    = min(results, key=lambda r: r.satisfaction).scenario.name if results else None

    return ScarcitySimReport(
        sim_id=f"scar_sim_{uuid.uuid4().hex[:8]}",
        results=results,
        passed=passed_c,
        failed=len(results) - passed_c,
        worst_case=worst,
        explanation=(f"Scarcity simulation: {len(results)} scenario(s). "
                     f"{passed_c} passed. Worst case: {worst}."),
    )
