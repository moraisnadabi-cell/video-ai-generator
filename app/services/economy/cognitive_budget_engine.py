"""
Cognitive Budget Engine — Phase 16.
Top-level budget management orchestrator: allocates cognitive budgets
per agent, tracks spending, detects exhaustion, triggers rebalancing,
and integrates ROI and opportunity cost analysis into spending decisions.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.services.economy import budget_balancer          as _bb
from app.services.economy import roi_evaluator            as _roi
from app.services.economy import opportunity_cost_engine  as _oce
from app.services.economy import investment_scoring_engine as _ise

logger = logging.getLogger(__name__)

_DEFAULT_BUDGET     = 100.0
_CYCLE_REPLENISH    = 0.10    # replenish 10% of allocated each cycle


@dataclass
class AgentBudget:
    agent_id:    str
    budget_type: str
    allocated:   float
    spent:       float
    reserved:    float
    updated_at:  float = field(default_factory=time.time)

    @property
    def remaining(self) -> float:
        return max(0.0, self.allocated - self.spent - self.reserved)

    @property
    def utilization(self) -> float:
        return round(self.spent / self.allocated, 4) if self.allocated > 0 else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id":    self.agent_id,
            "budget_type": self.budget_type,
            "allocated":   round(self.allocated, 4),
            "spent":       round(self.spent, 4),
            "reserved":    round(self.reserved, 4),
            "remaining":   round(self.remaining, 4),
            "utilization": self.utilization,
        }


@dataclass
class BudgetCycleResult:
    cycle_id:          str
    budgets:           List[AgentBudget]
    balance_report:    Dict[str, Any]
    roi_report:        Dict[str, Any]
    opp_cost_report:   Dict[str, Any]
    investment_report: Dict[str, Any]
    total_budget:      float
    total_spent:       float
    total_available:   float
    system_utilization: float
    explanation:       str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cycle_id":           self.cycle_id,
            "budgets":            [b.to_dict() for b in self.budgets],
            "balance_report":     self.balance_report,
            "roi_report":         self.roi_report,
            "opp_cost_report":    self.opp_cost_report,
            "investment_report":  self.investment_report,
            "total_budget":       round(self.total_budget, 3),
            "total_spent":        round(self.total_spent, 3),
            "total_available":    round(self.total_available, 3),
            "system_utilization": round(self.system_utilization, 4),
            "explanation":        self.explanation,
        }


class CognitiveBudgetEngine:
    def __init__(self) -> None:
        self._budgets: Dict[str, AgentBudget] = {}
        self._lock = asyncio.Lock()

    async def allocate(
        self, agent_id: str, budget_type: str = "compute",
        amount: float = _DEFAULT_BUDGET,
    ) -> AgentBudget:
        async with self._lock:
            budget = AgentBudget(
                agent_id=agent_id,
                budget_type=budget_type,
                allocated=amount,
                spent=0.0,
                reserved=0.0,
            )
            self._budgets[f"{agent_id}:{budget_type}"] = budget
            logger.info("[Budget] allocated %.2f %s to %s", amount, budget_type, agent_id)
            return budget

    async def spend(self, agent_id: str, amount: float, budget_type: str = "compute") -> bool:
        async with self._lock:
            key = f"{agent_id}:{budget_type}"
            b   = self._budgets.get(key)
            if not b or b.remaining < amount:
                return False
            b.spent      += amount
            b.updated_at  = time.time()
            return True

    async def reserve(self, agent_id: str, amount: float, budget_type: str = "compute") -> bool:
        async with self._lock:
            key = f"{agent_id}:{budget_type}"
            b   = self._budgets.get(key)
            if not b or b.remaining < amount:
                return False
            b.reserved   += amount
            b.updated_at  = time.time()
            return True

    async def replenish_cycle(self) -> None:
        async with self._lock:
            for b in self._budgets.values():
                replenish = b.allocated * _CYCLE_REPLENISH
                b.spent   = max(0.0, b.spent - replenish)
                b.updated_at = time.time()

    def run_cycle(
        self,
        investments:  List[Dict[str, Any]] = (),
        opp_options:  List[Dict[str, Any]] = (),
        context:      Optional[Dict[str, Any]] = None,
    ) -> BudgetCycleResult:
        budgets   = list(self._budgets.values())
        total_bud = sum(b.allocated for b in budgets)
        total_sp  = sum(b.spent for b in budgets)
        total_rem = sum(b.remaining for b in budgets)

        budget_dicts = [
            {"agent_id": b.agent_id, "allocated": b.allocated,
             "spent": b.spent, "remaining": b.remaining}
            for b in budgets
        ]

        bal_report  = _bb.balance(budget_dicts, total_pool=total_rem * 0.05, context=context).to_dict()
        roi_report  = _roi.evaluate(list(investments), context).to_dict() if investments else {}
        occ_report  = _oce.analyse(list(opp_options), context).to_dict() if opp_options else {}
        inv_report  = _ise.score(list(investments), context=context).to_dict() if investments else {}

        sys_util = total_sp / total_bud if total_bud > 0 else 0.0

        return BudgetCycleResult(
            cycle_id=f"bcycle_{uuid.uuid4().hex[:10]}",
            budgets=budgets,
            balance_report=bal_report,
            roi_report=roi_report,
            opp_cost_report=occ_report,
            investment_report=inv_report,
            total_budget=total_bud,
            total_spent=total_sp,
            total_available=total_rem,
            system_utilization=sys_util,
            explanation=(f"Budget cycle complete. "
                         f"System utilization: {sys_util:.1%}. "
                         f"{len(budgets)} agent budget(s) tracked."),
        )

    def snapshot(self) -> Dict[str, Any]:
        budgets = list(self._budgets.values())
        return {
            "total_agents":  len(budgets),
            "total_budget":  round(sum(b.allocated for b in budgets), 3),
            "total_spent":   round(sum(b.spent for b in budgets), 3),
            "total_available": round(sum(b.remaining for b in budgets), 3),
            "budgets":       [b.to_dict() for b in budgets],
        }


_engine: Optional[CognitiveBudgetEngine] = None


def get_engine() -> CognitiveBudgetEngine:
    global _engine
    if _engine is None:
        _engine = CognitiveBudgetEngine()
    return _engine


def run_cycle(
    investments: List[Dict[str, Any]] = (),
    opp_options: List[Dict[str, Any]] = (),
    context:     Optional[Dict[str, Any]] = None,
) -> BudgetCycleResult:
    return get_engine().run_cycle(investments, opp_options, context)
