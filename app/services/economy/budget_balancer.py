"""
Budget Balancer — Phase 16.
Redistributes cognitive budgets across agents and subsystems
to correct imbalances, prevent exhaustion, and ensure fair allocation.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_EXHAUSTION_THRESHOLD = 0.10   # remaining < 10% of allocated
_OVERFLOW_THRESHOLD   = 0.05   # spending < 5% of allocated — over-provisioned
_REBALANCE_BAND       = 0.15   # redistribute up to 15% of pool per cycle


@dataclass
class BalanceAction:
    action_id:   str
    from_agent:  str
    to_agent:    str
    amount:      float
    reason:      str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_id":  self.action_id,
            "from_agent": self.from_agent,
            "to_agent":   self.to_agent,
            "amount":     round(self.amount, 4),
            "reason":     self.reason,
        }


@dataclass
class BalanceReport:
    report_id:          str
    actions:            List[BalanceAction]
    exhausted_agents:   List[str]
    surplus_agents:     List[str]
    total_transferred:  float
    balance_score:      float    # 0=unbalanced 1=perfectly balanced
    explanation:        str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":         self.report_id,
            "actions":           [a.to_dict() for a in self.actions],
            "exhausted_agents":  self.exhausted_agents,
            "surplus_agents":    self.surplus_agents,
            "total_transferred": round(self.total_transferred, 4),
            "balance_score":     round(self.balance_score, 3),
            "explanation":       self.explanation,
        }


def balance(
    agent_budgets: List[Dict[str, Any]],   # {agent_id, allocated, spent, remaining}
    total_pool:    float = 0.0,
    context:       Optional[Dict[str, Any]] = None,
) -> BalanceReport:
    actions: List[BalanceAction] = []
    exhausted: List[str] = []
    surplus:   List[str] = []
    total_transferred = 0.0

    pool = total_pool
    # Identify exhausted (need budget) and surplus (have excess)
    needy   = []
    donors  = []
    for b in agent_budgets:
        allocated = float(b.get("allocated", 0.0))
        remaining = float(b.get("remaining", 0.0))
        spent     = float(b.get("spent", 0.0))
        agent_id  = b.get("agent_id", "unknown")
        if allocated <= 0:
            continue
        util = spent / allocated if allocated > 0 else 0
        rem_ratio = remaining / allocated if allocated > 0 else 1.0

        if rem_ratio < _EXHAUSTION_THRESHOLD:
            exhausted.append(agent_id)
            needy.append({"agent_id": agent_id, "deficit": allocated * 0.25})
        elif util < _OVERFLOW_THRESHOLD:
            surplus.append(agent_id)
            donate = remaining * _REBALANCE_BAND
            donors.append({"agent_id": agent_id, "surplus": donate})
            pool += donate

    # Distribute pool to needy agents
    for need in needy:
        available = pool
        if available <= 0:
            break
        give = min(need["deficit"], available, available * 0.50)
        pool -= give
        total_transferred += give
        donor = donors[0]["agent_id"] if donors else "global_pool"
        actions.append(BalanceAction(
            action_id=f"bal_{uuid.uuid4().hex[:8]}",
            from_agent=donor,
            to_agent=need["agent_id"],
            amount=give,
            reason=f"{need['agent_id']} budget < {_EXHAUSTION_THRESHOLD:.0%} remaining.",
        ))

    # Balance score: 0 unbalanced, 1 perfectly even
    utilizations = []
    for b in agent_budgets:
        allocated = float(b.get("allocated", 0))
        spent     = float(b.get("spent", 0))
        if allocated > 0:
            utilizations.append(spent / allocated)
    if utilizations:
        avg_u  = sum(utilizations) / len(utilizations)
        var    = sum((u - avg_u) ** 2 for u in utilizations) / len(utilizations)
        balance_score = max(0.0, 1.0 - var * 4)
    else:
        balance_score = 1.0

    notes = [f"{len(actions)} rebalance action(s)."]
    if exhausted:
        notes.append(f"Exhausted: {', '.join(exhausted)}.")
    if surplus:
        notes.append(f"Surplus: {', '.join(surplus)}.")
    notes.append(f"Balance score: {balance_score:.3f}.")

    return BalanceReport(
        report_id=f"bal_{uuid.uuid4().hex[:10]}",
        actions=actions,
        exhausted_agents=exhausted,
        surplus_agents=surplus,
        total_transferred=total_transferred,
        balance_score=balance_score,
        explanation=" ".join(notes),
    )
