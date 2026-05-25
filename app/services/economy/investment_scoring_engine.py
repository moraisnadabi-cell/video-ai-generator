"""
Investment Scoring Engine — Phase 16.
Scores prospective cognitive compute investments by expected return,
risk-adjusted value, and alignment with platform strategic objectives.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_OBJECTIVE_WEIGHTS: Dict[str, float] = {
    "growth":      0.30,
    "efficiency":  0.25,
    "resilience":  0.20,
    "innovation":  0.15,
    "compliance":  0.10,
}


@dataclass
class InvestmentScore:
    score_id:          str
    investment_id:     str
    agent_id:          str
    resource_type:     str
    amount:            float
    expected_return:   float
    risk_score:        float        # 0=no risk, 1=maximum risk
    objective_align:   float        # 0-1 alignment with platform objectives
    risk_adj_return:   float        # expected_return * (1 - risk_score)
    composite_score:   float        # weighted final score 0-1
    recommendation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score_id":         self.score_id,
            "investment_id":    self.investment_id,
            "agent_id":         self.agent_id,
            "resource_type":    self.resource_type,
            "amount":           round(self.amount, 3),
            "expected_return":  round(self.expected_return, 4),
            "risk_score":       round(self.risk_score, 3),
            "objective_align":  round(self.objective_align, 3),
            "risk_adj_return":  round(self.risk_adj_return, 4),
            "composite_score":  round(self.composite_score, 4),
            "recommendation":   self.recommendation,
        }


@dataclass
class InvestmentScoringReport:
    report_id:      str
    scores:         List[InvestmentScore]
    top_investments: List[str]
    total_amount:   float
    avg_score:      float
    explanation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":       self.report_id,
            "scores":          [s.to_dict() for s in self.scores],
            "top_investments": self.top_investments,
            "total_amount":    round(self.total_amount, 3),
            "avg_score":       round(self.avg_score, 4),
            "explanation":     self.explanation,
        }


def score(
    investments: List[Dict[str, Any]],
    active_objectives: Optional[List[str]] = None,
    context:     Optional[Dict[str, Any]] = None,
) -> InvestmentScoringReport:
    """
    investments: list of dicts with:
        investment_id, agent_id, resource_type, amount,
        expected_return (ratio), risk_score (0-1),
        objectives (list of objective names this investment serves)
    active_objectives: filter to only weight these objectives
    """
    obj_weights = dict(_OBJECTIVE_WEIGHTS)
    if active_objectives:
        total_w = sum(obj_weights.get(o, 0) for o in active_objectives)
        if total_w > 0:
            obj_weights = {k: (v / total_w if k in active_objectives else 0)
                           for k, v in obj_weights.items()}

    scored: List[InvestmentScore] = []
    total_amount = 0.0

    for inv in investments:
        amount        = float(inv.get("amount", 0.0))
        exp_return    = float(inv.get("expected_return", 1.0))
        risk          = float(inv.get("risk_score", 0.5))
        inv_objectives = inv.get("objectives", ["growth"])
        obj_align     = sum(obj_weights.get(o, 0) for o in inv_objectives)

        risk_adj = exp_return * (1.0 - risk * 0.60)
        # Composite: 40% risk-adj return + 30% objective align + 20% raw return + 10% inv size penalty
        size_penalty = max(0.0, 1.0 - amount / 1000.0)   # large investments get slight discount
        composite = min(1.0, (
            risk_adj     * 0.40 +
            obj_align    * 0.30 +
            exp_return   * 0.20 +
            size_penalty * 0.10
        ))

        if composite >= 0.75:
            rec = "High-priority investment. Approve immediately."
        elif composite >= 0.55:
            rec = "Good investment. Approve with standard review."
        elif composite >= 0.35:
            rec = "Moderate investment. Approve with conditions."
        else:
            rec = "Low-value investment. Defer or decline."

        scored.append(InvestmentScore(
            score_id=f"is_{uuid.uuid4().hex[:8]}",
            investment_id=inv.get("investment_id", f"inv_{uuid.uuid4().hex[:6]}"),
            agent_id=inv.get("agent_id", "unknown"),
            resource_type=inv.get("resource_type", "cpu"),
            amount=amount,
            expected_return=exp_return,
            risk_score=risk,
            objective_align=obj_align,
            risk_adj_return=risk_adj,
            composite_score=composite,
            recommendation=rec,
        ))
        total_amount += amount

    scored_sorted = sorted(scored, key=lambda s: -s.composite_score)
    avg_score = sum(s.composite_score for s in scored) / max(len(scored), 1)
    top = [s.investment_id for s in scored_sorted[:3]]

    return InvestmentScoringReport(
        report_id=f"inv_rpt_{uuid.uuid4().hex[:8]}",
        scores=scored_sorted,
        top_investments=top,
        total_amount=total_amount,
        avg_score=avg_score,
        explanation=(f"Scored {len(scored)} investment(s). "
                     f"Avg score: {avg_score:.3f}. Top: {', '.join(top)}."),
    )
