"""
Strategic Compute Allocator — Phase 16.
Main allocation orchestrator: takes a batch of agent compute requests,
scores them by strategic value, applies fairness constraints, runs
efficiency analysis, produces an allocation plan, and triggers
adaptive scaling when needed.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.services.economy import strategic_value_evaluator as _sve
from app.services.economy import compute_efficiency_engine  as _cee
from app.services.economy import workload_optimizer         as _wlo
from app.services.economy import adaptive_scaling_engine    as _ase

logger = logging.getLogger(__name__)

_MIN_GRANT_RATIO  = 0.10   # always give at least 10% of requested
_MAX_GRANT_RATIO  = 1.00   # cap at 100%
_FAIRNESS_CAP     = 0.40   # single agent cannot consume >40% of any resource pool


@dataclass
class AllocationGrant:
    grant_id:        str
    agent_id:        str
    resource_type:   str
    requested:       float
    granted:         float
    grant_ratio:     float
    strategic_score: float
    priority_rank:   str
    reason:          str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "grant_id":        self.grant_id,
            "agent_id":        self.agent_id,
            "resource_type":   self.resource_type,
            "requested":       round(self.requested, 3),
            "granted":         round(self.granted, 3),
            "grant_ratio":     round(self.grant_ratio, 3),
            "strategic_score": round(self.strategic_score, 4),
            "priority_rank":   self.priority_rank,
            "reason":          self.reason,
        }


@dataclass
class AllocationPlan:
    plan_id:            str
    grants:             List[AllocationGrant]
    efficiency_report:  Dict[str, Any]
    optimization_plan:  Dict[str, Any]
    scaling_plan:       Dict[str, Any]
    total_granted:      Dict[str, float]
    total_requested:    Dict[str, float]
    satisfaction_rate:  float
    fairness_violations: List[str]
    explanation:        str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id":             self.plan_id,
            "grants":              [g.to_dict() for g in self.grants],
            "efficiency_report":   self.efficiency_report,
            "optimization_plan":   self.optimization_plan,
            "scaling_plan":        self.scaling_plan,
            "total_granted":       {k: round(v, 3) for k, v in self.total_granted.items()},
            "total_requested":     {k: round(v, 3) for k, v in self.total_requested.items()},
            "satisfaction_rate":   round(self.satisfaction_rate, 3),
            "fairness_violations": self.fairness_violations,
            "explanation":         self.explanation,
        }


def allocate(
    requests:          List[Dict[str, Any]],
    available_by_type: Dict[str, float],
    context:           Optional[Dict[str, Any]] = None,
) -> AllocationPlan:
    """
    requests: list of dicts with keys:
        agent_id, resource_type, quantity, agent_tier, urgency, impact,
        roi_estimate, age_s, current_allocated, current_consumed
    available_by_type: {resource_type: available_units}
    """
    # 1. Score all requests
    scored = _sve.rank_requests(requests)

    # 2. Allocate by descending score, respecting pool limits and fairness
    pool = {k: float(v) for k, v in available_by_type.items()}
    pool_total = dict(pool)
    grants: List[AllocationGrant] = []
    total_requested: Dict[str, float] = {}
    total_granted:   Dict[str, float] = {}
    fairness_violations: List[str] = []

    # Track per-agent grants to enforce fairness cap
    agent_grant_sum: Dict[str, Dict[str, float]] = {}

    for sv in scored:
        rt     = sv.resource_type
        req_id = [r for r in requests if r.get("agent_id") == sv.agent_id and
                  r.get("resource_type") == rt]
        qty    = float(req_id[0].get("quantity", 1.0)) if req_id else sv.quantity

        total_requested[rt] = total_requested.get(rt, 0.0) + qty

        avail = pool.get(rt, 0.0)
        cap   = pool_total.get(rt, qty)

        # Fairness: cap per-agent share at _FAIRNESS_CAP of total pool
        agent_grants = agent_grant_sum.setdefault(sv.agent_id, {})
        agent_already = agent_grants.get(rt, 0.0)
        fair_limit     = cap * _FAIRNESS_CAP - agent_already
        if fair_limit <= 0:
            fairness_violations.append(sv.agent_id)
            granted = 0.0
            reason  = f"Fairness cap reached for {sv.agent_id} on {rt}."
        else:
            # Score-weighted grant ratio
            base_ratio = min(1.0, sv.score + _MIN_GRANT_RATIO)
            want       = qty * base_ratio
            granted    = round(min(want, avail, fair_limit), 4)
            granted    = max(0.0, granted)
            pool[rt]   = max(0.0, pool[rt] - granted)
            agent_grants[rt] = agent_already + granted
            reason = (
                f"Score={sv.score:.3f} → granted {granted:.2f}/{qty:.2f} "
                f"(ratio {granted/qty:.0%})" if qty > 0 else "Zero quantity requested."
            )

        total_granted[rt] = total_granted.get(rt, 0.0) + granted
        grant_ratio = (granted / qty) if qty > 0 else 0.0

        grants.append(AllocationGrant(
            grant_id=f"grant_{uuid.uuid4().hex[:8]}",
            agent_id=sv.agent_id,
            resource_type=rt,
            requested=qty,
            granted=granted,
            grant_ratio=grant_ratio,
            strategic_score=sv.score,
            priority_rank=sv.priority_rank,
            reason=reason,
        ))

    # 3. Efficiency assessment on current allocations
    eff_inputs = [
        {"agent_id": r.get("agent_id"), "resource_type": r.get("resource_type"),
         "allocated": r.get("current_allocated", 0.0), "consumed": r.get("current_consumed", 0.0)}
        for r in requests
        if r.get("current_allocated", 0.0) > 0
    ]
    eff_report = _cee.assess(eff_inputs, context).to_dict() if eff_inputs else {}

    # 4. Workload optimisation hint
    wl_inputs = [
        {"agent_id": r.get("agent_id"), "resource_type": r.get("resource_type"),
         "size": r.get("quantity", 1.0), "priority": 0.5}
        for r in requests
    ]
    opt_plan = _wlo.optimize(wl_inputs, context=context).to_dict()

    # 5. Adaptive scaling
    util_by_type: Dict[str, float] = {}
    for rt in pool_total:
        avail = pool.get(rt, 0.0)
        tot   = pool_total.get(rt, 1.0)
        util_by_type[rt] = 1.0 - (avail / tot) if tot > 0 else 0.0
    scale_plan = _ase.plan(util_by_type, pool_total, context).to_dict()

    # Satisfaction rate
    total_req_sum   = sum(total_requested.values()) or 1.0
    total_grant_sum = sum(total_granted.values())
    sat_rate = total_grant_sum / total_req_sum

    notes = [f"Allocated {total_grant_sum:.1f} units across {len(grants)} grants."]
    if fairness_violations:
        notes.append(f"Fairness cap triggered for: {', '.join(set(fairness_violations))}.")
    notes.append(f"Satisfaction rate: {sat_rate:.1%}.")

    return AllocationPlan(
        plan_id=f"alloc_{uuid.uuid4().hex[:10]}",
        grants=grants,
        efficiency_report=eff_report,
        optimization_plan=opt_plan,
        scaling_plan=scale_plan,
        total_granted=total_granted,
        total_requested=total_requested,
        satisfaction_rate=sat_rate,
        fairness_violations=list(set(fairness_violations)),
        explanation=" ".join(notes),
    )
