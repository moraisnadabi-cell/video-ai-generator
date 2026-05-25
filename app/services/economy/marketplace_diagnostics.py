"""
Marketplace Diagnostics — Phase 16.
Health checks for the resource marketplace: liquidity, spread analysis,
price manipulation detection, and order-book anomalies.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_SPREAD_ALERT_THRESHOLD  = 0.30   # spread > 30% of mid-price
_LIQUIDITY_MIN           = 0.20   # supply/demand ratio below this = illiquid
_MANIPULATION_VOL_SPIKE  = 5.0    # volume spike >5× baseline


@dataclass
class DiagnosticIssue:
    issue_id:    str
    severity:    str     # info / warning / critical
    category:    str
    description: str
    recommendation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "issue_id":       self.issue_id,
            "severity":       self.severity,
            "category":       self.category,
            "description":    self.description,
            "recommendation": self.recommendation,
        }


@dataclass
class MarketplaceDiagnosticsReport:
    report_id:      str
    issues:         List[DiagnosticIssue]
    health_score:   float
    liquidity_by_type: Dict[str, float]
    spread_by_type:    Dict[str, float]
    manipulation_flags: List[str]
    explanation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":        self.report_id,
            "issues":           [i.to_dict() for i in self.issues],
            "health_score":     round(self.health_score, 3),
            "liquidity_by_type": {k: round(v, 3) for k, v in self.liquidity_by_type.items()},
            "spread_by_type":    {k: round(v, 4) for k, v in self.spread_by_type.items()},
            "manipulation_flags": self.manipulation_flags,
            "explanation":      self.explanation,
        }


def diagnose(
    market_state: Dict[str, Any],
    baseline_volume: Optional[Dict[str, float]] = None,
    context:         Optional[Dict[str, Any]] = None,
) -> MarketplaceDiagnosticsReport:
    issues: List[DiagnosticIssue] = []
    manipulation_flags: List[str] = []

    supply_demand = market_state.get("supply_demand", {})
    prices        = market_state.get("prices", {})
    scarcity      = market_state.get("scarcity_index", {})
    recent_trades = market_state.get("recent_trades", [])
    total_volume  = float(market_state.get("total_volume", 0.0))

    # Liquidity check
    liquidity: Dict[str, float] = {}
    for rt, sd in supply_demand.items():
        supply  = float(sd.get("supply", 0.0))
        demand  = float(sd.get("demand", 0.0))
        if demand > 0:
            liq = supply / (demand + supply * 0.01)
        else:
            liq = 1.0
        liquidity[rt] = round(liq, 3)
        if liq < _LIQUIDITY_MIN:
            issues.append(DiagnosticIssue(
                issue_id=f"diag_{uuid.uuid4().hex[:6]}",
                severity="critical",
                category="liquidity",
                description=f"Illiquid market for {rt}: liquidity={liq:.3f}",
                recommendation=f"Post additional supply offers for {rt}.",
            ))

    # Spread analysis (synthetic: scarcity as proxy)
    spread: Dict[str, float] = {}
    for rt, sc in scarcity.items():
        base   = float(prices.get(rt, 1.0))
        sp     = sc * base * 0.20   # estimated spread
        spread[rt] = round(sp, 4)
        if sc > 0.70:
            issues.append(DiagnosticIssue(
                issue_id=f"diag_{uuid.uuid4().hex[:6]}",
                severity="warning",
                category="spread",
                description=f"High scarcity ({sc:.2f}) causing wide spread for {rt}.",
                recommendation=f"Increase supply or cap demand for {rt}.",
            ))

    # Volume spike / manipulation detection
    if baseline_volume:
        for rt, vol in baseline_volume.items():
            rt_trades = [t for t in recent_trades if t.get("resource_type") == rt]
            rt_vol    = sum(float(t.get("quantity", 0)) for t in rt_trades)
            if vol > 0 and rt_vol / vol >= _MANIPULATION_VOL_SPIKE:
                manipulation_flags.append(rt)
                issues.append(DiagnosticIssue(
                    issue_id=f"diag_{uuid.uuid4().hex[:6]}",
                    severity="critical",
                    category="manipulation",
                    description=f"Volume spike ×{rt_vol/vol:.1f} for {rt} — possible manipulation.",
                    recommendation=f"Investigate high-volume agents for {rt} hoarding.",
                ))

    # Market health overall
    crit  = sum(1 for i in issues if i.severity == "critical")
    warns = sum(1 for i in issues if i.severity == "warning")
    health = max(0.0, 1.0 - crit * 0.20 - warns * 0.05)

    notes = [f"{len(issues)} issue(s) found."]
    if manipulation_flags:
        notes.append(f"Possible manipulation: {', '.join(manipulation_flags)}.")
    notes.append(f"Market health: {health:.3f}.")

    return MarketplaceDiagnosticsReport(
        report_id=f"mdd_{uuid.uuid4().hex[:8]}",
        issues=issues,
        health_score=health,
        liquidity_by_type=liquidity,
        spread_by_type=spread,
        manipulation_flags=manipulation_flags,
        explanation=" ".join(notes),
    )
