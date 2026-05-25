"""
Scarcity Evaluator — Phase 16.
Computes per-type and aggregate scarcity indices from the resource registry.
Triggers reallocation recommendations when thresholds are breached.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_WARN_THRESHOLD     = 0.65
_CRITICAL_THRESHOLD = 0.85
_REALLOC_THRESHOLD  = 0.90


@dataclass
class ScarcitySignal:
    resource_type:   str
    scarcity_index:  float   # 0.0 = abundant  1.0 = fully exhausted
    severity:        str     # ok / warning / critical / emergency
    supply:          float
    demand:          float
    recommendation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "resource_type":  self.resource_type,
            "scarcity_index": round(self.scarcity_index, 3),
            "severity":       self.severity,
            "supply":         round(self.supply, 3),
            "demand":         round(self.demand, 3),
            "recommendation": self.recommendation,
        }


@dataclass
class ScarcityReport:
    report_id:           str
    signals:             List[ScarcitySignal]
    aggregate_index:     float
    critical_types:      List[str]
    warning_types:       List[str]
    realloc_recommended: bool
    explanation:         str
    ts:                  float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":           self.report_id,
            "signals":             [s.to_dict() for s in self.signals],
            "aggregate_index":     round(self.aggregate_index, 3),
            "critical_types":      self.critical_types,
            "warning_types":       self.warning_types,
            "realloc_recommended": self.realloc_recommended,
            "explanation":         self.explanation,
            "ts":                  self.ts,
        }


def evaluate(
    supply_by_type: Dict[str, float],
    demand_by_type: Dict[str, float],
    context: Optional[Dict[str, Any]] = None,
) -> ScarcityReport:
    import uuid
    signals: List[ScarcitySignal] = []
    critical_types: List[str] = []
    warning_types:  List[str] = []

    all_types = set(supply_by_type) | set(demand_by_type)
    for rtype in sorted(all_types):
        supply = supply_by_type.get(rtype, 0.0)
        demand = demand_by_type.get(rtype, 0.0)
        if supply <= 0 and demand <= 0:
            idx = 0.0
        elif supply <= 0:
            idx = 1.0
        else:
            idx = min(1.0, demand / (supply + demand * 0.01))

        if idx >= _CRITICAL_THRESHOLD:
            severity = "critical" if idx < _REALLOC_THRESHOLD else "emergency"
            rec = f"Immediately reallocate or scale {rtype}. Demand overwhelms supply."
            critical_types.append(rtype)
        elif idx >= _WARN_THRESHOLD:
            severity = "warning"
            rec = f"Monitor {rtype} closely — supply buffer shrinking."
            warning_types.append(rtype)
        else:
            severity = "ok"
            rec = f"{rtype} supply adequate."

        signals.append(ScarcitySignal(
            resource_type=rtype, scarcity_index=idx,
            severity=severity, supply=supply, demand=demand,
            recommendation=rec,
        ))

    aggregate = sum(s.scarcity_index for s in signals) / max(len(signals), 1)
    realloc = aggregate >= _WARN_THRESHOLD or bool(critical_types)

    parts = []
    if critical_types:
        parts.append(f"CRITICAL scarcity: {', '.join(critical_types)}.")
    if warning_types:
        parts.append(f"Warning pressure: {', '.join(warning_types)}.")
    if not parts:
        parts.append("Scarcity levels nominal across all resource types.")

    return ScarcityReport(
        report_id=f"scar_{uuid.uuid4().hex[:10]}",
        signals=signals,
        aggregate_index=aggregate,
        critical_types=critical_types,
        warning_types=warning_types,
        realloc_recommended=realloc,
        explanation=" ".join(parts),
    )
