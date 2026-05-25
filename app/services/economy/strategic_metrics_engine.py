"""
Strategic Metrics Engine — Phase 16.
Computes KPIs for the cognitive economy layer:
market efficiency, allocation quality, negotiation health,
budget discipline, and strategic ROI.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class StrategicKPI:
    kpi_id:      str
    name:        str
    value:       float
    target:      float
    delta:       float      # value - target
    status:      str        # on_track / at_risk / critical
    trend:       str        # improving / stable / degrading
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kpi_id":      self.kpi_id,
            "name":        self.name,
            "value":       round(self.value, 4),
            "target":      round(self.target, 4),
            "delta":       round(self.delta, 4),
            "status":      self.status,
            "trend":       self.trend,
            "explanation": self.explanation,
        }


@dataclass
class StrategicMetricsReport:
    report_id:          str
    kpis:               List[StrategicKPI]
    overall_health:     float
    on_track_count:     int
    at_risk_count:      int
    critical_count:     int
    strategic_score:    float
    explanation:        str
    ts:                 float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":       self.report_id,
            "kpis":            [k.to_dict() for k in self.kpis],
            "overall_health":  round(self.overall_health, 3),
            "on_track_count":  self.on_track_count,
            "at_risk_count":   self.at_risk_count,
            "critical_count":  self.critical_count,
            "strategic_score": round(self.strategic_score, 3),
            "explanation":     self.explanation,
            "ts":              self.ts,
        }


_KPI_TARGETS = {
    "market_efficiency":      0.85,
    "allocation_satisfaction": 0.80,
    "negotiation_success_rate": 0.75,
    "budget_utilization":     0.70,
    "avg_roi":                1.50,
    "cooperation_score":      0.60,
    "fairness_index":         0.80,
}

_PREV_VALUES: Dict[str, float] = {}


def assess(
    metrics: Dict[str, float],
    context: Optional[Dict[str, Any]] = None,
) -> StrategicMetricsReport:
    kpis: List[StrategicKPI] = []
    on_track = at_risk = critical_c = 0

    for name, target in _KPI_TARGETS.items():
        value = float(metrics.get(name, target * 0.70))
        delta = value - target
        prev  = _PREV_VALUES.get(name, value)
        if value > prev + 0.01:   trend = "improving"
        elif value < prev - 0.01: trend = "degrading"
        else:                     trend = "stable"
        _PREV_VALUES[name] = value

        if delta >= 0:
            status = "on_track"; on_track += 1
        elif delta >= -0.10:
            status = "at_risk";  at_risk  += 1
        else:
            status = "critical"; critical_c += 1

        kpis.append(StrategicKPI(
            kpi_id=f"kpi_{uuid.uuid4().hex[:6]}",
            name=name, value=value, target=target, delta=delta,
            status=status, trend=trend,
            explanation=f"{name}: {value:.3f} vs target {target:.3f} ({status}, {trend})",
        ))

    n         = max(len(kpis), 1)
    health    = (on_track * 1.0 + at_risk * 0.5) / n
    strat_sc  = sum(k.value / max(k.target, 0.001) for k in kpis) / n

    notes = []
    if critical_c:
        notes.append(f"{critical_c} KPI(s) critical.")
    elif at_risk:
        notes.append(f"{at_risk} KPI(s) at risk.")
    else:
        notes.append("All KPIs on track.")
    notes.append(f"Strategic score: {strat_sc:.3f}.")

    return StrategicMetricsReport(
        report_id=f"sm_{uuid.uuid4().hex[:8]}",
        kpis=kpis,
        overall_health=round(health, 3),
        on_track_count=on_track,
        at_risk_count=at_risk,
        critical_count=critical_c,
        strategic_score=round(strat_sc, 3),
        explanation=" ".join(notes),
        ts=time.time(),
    )
