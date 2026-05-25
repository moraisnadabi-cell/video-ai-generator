"""
Fairness Controller — Phase 16.
Ensures equitable resource distribution using Gini coefficient monitoring,
proportional share analysis, and fairness-corrective rebalancing hints.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_GINI_WARN     = 0.35   # Gini > 0.35 = concerning inequality
_GINI_CRITICAL = 0.50   # Gini > 0.50 = severe inequality


def _gini(values: List[float]) -> float:
    if not values or all(v == 0 for v in values):
        return 0.0
    n     = len(values)
    vals  = sorted(values)
    total = sum(vals) or 1.0
    cum   = 0.0
    for i, v in enumerate(vals):
        cum += (2 * (i + 1) - n - 1) * v
    return round(abs(cum) / (n * total), 4)


@dataclass
class FairnessReport:
    report_id:         str
    gini_by_type:      Dict[str, float]
    avg_gini:          float
    fairness_level:    str      # equitable / moderate / concerning / severe
    underserved:       List[str]
    overserved:        List[str]
    correction_hints:  List[str]
    explanation:       str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":        self.report_id,
            "gini_by_type":     {k: round(v, 4) for k, v in self.gini_by_type.items()},
            "avg_gini":         round(self.avg_gini, 4),
            "fairness_level":   self.fairness_level,
            "underserved":      self.underserved,
            "overserved":       self.overserved,
            "correction_hints": self.correction_hints,
            "explanation":      self.explanation,
        }


def assess(
    grants:  List[Dict[str, Any]],   # {agent_id, resource_type, granted, requested}
    context: Optional[Dict[str, Any]] = None,
) -> FairnessReport:
    by_type: Dict[str, Dict[str, float]] = {}
    for g in grants:
        rt = g.get("resource_type", "cpu")
        ag = g.get("agent_id", "unknown")
        if rt not in by_type:
            by_type[rt] = {}
        by_type[rt][ag] = float(g.get("granted", 0.0))

    gini_by_type: Dict[str, float] = {}
    for rt, ag_grants in by_type.items():
        gini_by_type[rt] = _gini(list(ag_grants.values()))

    avg_gini = sum(gini_by_type.values()) / max(len(gini_by_type), 1)

    if avg_gini >= _GINI_CRITICAL:
        level = "severe"
    elif avg_gini >= _GINI_WARN:
        level = "concerning"
    elif avg_gini >= 0.20:
        level = "moderate"
    else:
        level = "equitable"

    # Identify underserved and overserved
    underserved: List[str] = []
    overserved:  List[str] = []
    agent_ratios: Dict[str, List[float]] = {}
    for g in grants:
        ag   = g.get("agent_id", "unknown")
        req  = float(g.get("requested", 0))
        got  = float(g.get("granted", 0))
        if req > 0:
            agent_ratios.setdefault(ag, []).append(got / req)
    for ag, ratios in agent_ratios.items():
        avg_ratio = sum(ratios) / len(ratios)
        if avg_ratio < 0.40:
            underserved.append(ag)
        elif avg_ratio > 0.90 and len(ratios) > 1:
            overserved.append(ag)

    hints = []
    if level in ("severe", "concerning"):
        hints.append("Apply proportional-share algorithm to next allocation cycle.")
        hints.append("Consider max-min fairness: increase minimum guaranteed grants.")
    if underserved:
        hints.append(f"Prioritise underserved agents: {', '.join(underserved[:3])}.")
    if overserved:
        hints.append(f"Cap overserved agents: {', '.join(overserved[:3])}.")
    if not hints:
        hints.append("Distribution is equitable. No corrections required.")

    return FairnessReport(
        report_id=f"fair_{uuid.uuid4().hex[:8]}",
        gini_by_type=gini_by_type,
        avg_gini=avg_gini,
        fairness_level=level,
        underserved=underserved[:5],
        overserved=overserved[:5],
        correction_hints=hints,
        explanation=(f"Fairness assessment: Gini={avg_gini:.4f} ({level}). "
                     f"{len(underserved)} underserved, {len(overserved)} overserved agent(s)."),
    )
