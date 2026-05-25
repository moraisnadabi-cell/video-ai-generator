"""Discovers optimization opportunities from ranked hypothesis data."""
from __future__ import annotations
from dataclasses import dataclass
import uuid

_IMPACT_THRESHOLD    = 0.65
_NOVELTY_THRESHOLD   = 0.55
_TESTABILITY_FLOOR   = 0.40


@dataclass
class OptimizationOpportunity:
    opportunity_id: str
    hypothesis_id: str
    opportunity_type: str  # quick_win/strategic/exploratory
    description: str
    estimated_impact: float
    effort_estimate: str  # low/medium/high
    priority_score: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class DiscoveryResult:
    total: int
    quick_wins: int
    strategic_count: int
    exploratory_count: int
    opportunities: list[OptimizationOpportunity]

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "quick_wins": self.quick_wins,
            "strategic_count": self.strategic_count,
            "exploratory_count": self.exploratory_count,
            "opportunities": [o.to_dict() for o in self.opportunities],
        }


def discover(ranked_hypotheses: list[dict]) -> DiscoveryResult:
    """
    ranked_hypotheses: list of dicts with keys: hypothesis_id, rank_score,
                       strategic_value, novelty, testability, statement
    """
    opportunities: list[OptimizationOpportunity] = []
    for h in ranked_hypotheses:
        sv  = h.get("strategic_value", 0.5)
        nov = h.get("novelty", 0.5)
        tst = h.get("testability", 0.5)
        rs  = h.get("rank_score", 0.5)

        if tst < _TESTABILITY_FLOOR:
            continue

        if sv >= _IMPACT_THRESHOLD and tst >= 0.60:
            otype = "quick_win"
            effort = "low"
        elif sv >= _IMPACT_THRESHOLD and nov >= _NOVELTY_THRESHOLD:
            otype = "strategic"
            effort = "medium"
        else:
            otype = "exploratory"
            effort = "high"

        priority = round((sv * 0.40 + nov * 0.30 + tst * 0.30), 4)
        stmt = h.get("statement", "")[:100]
        opportunities.append(
            OptimizationOpportunity(
                opportunity_id=str(uuid.uuid4()),
                hypothesis_id=h.get("hypothesis_id", ""),
                opportunity_type=otype,
                description=f"[{otype.upper()}] {stmt}",
                estimated_impact=round(sv, 3),
                effort_estimate=effort,
                priority_score=priority,
            )
        )

    opportunities.sort(key=lambda o: o.priority_score, reverse=True)
    qw = sum(1 for o in opportunities if o.opportunity_type == "quick_win")
    st = sum(1 for o in opportunities if o.opportunity_type == "strategic")
    ex = sum(1 for o in opportunities if o.opportunity_type == "exploratory")
    return DiscoveryResult(
        total=len(opportunities),
        quick_wins=qw,
        strategic_count=st,
        exploratory_count=ex,
        opportunities=opportunities,
    )
