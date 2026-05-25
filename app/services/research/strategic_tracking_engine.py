"""Tracks strategic KPIs for the research layer."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

_KPI_TARGETS = {
    "hypothesis_confirmation_rate": 0.40,
    "experiment_success_rate": 0.60,
    "discovery_rate_per_cycle": 1.0,
    "avg_confidence_floor": 0.55,
    "recursive_depth_utilized": 0.50,
    "memory_recall_rate": 0.70,
}


@dataclass
class KPIResult:
    kpi: str
    value: float
    target: float
    met: bool
    gap: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class StrategicTrackingReport:
    report_id: str
    kpis: list[KPIResult]
    kpis_met: int
    kpis_missed: int
    overall_health: str
    created_at: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "kpis_met": self.kpis_met,
            "kpis_missed": self.kpis_missed,
            "overall_health": self.overall_health,
            "created_at": self.created_at,
            "kpis": [k.to_dict() for k in self.kpis],
        }


def track(metrics: dict) -> StrategicTrackingReport:
    results: list[KPIResult] = []
    for kpi, target in _KPI_TARGETS.items():
        value = metrics.get(kpi, 0.0)
        met = value >= target
        gap = round(target - value, 3) if not met else 0.0
        results.append(KPIResult(kpi=kpi, value=round(value, 3), target=target, met=met, gap=gap))

    met_count  = sum(1 for r in results if r.met)
    miss_count = len(results) - met_count
    rate = met_count / len(results) if results else 0.0
    health = "excellent" if rate >= 0.85 else ("good" if rate >= 0.65 else ("fair" if rate >= 0.45 else "poor"))

    return StrategicTrackingReport(
        report_id=str(uuid.uuid4()),
        kpis=results,
        kpis_met=met_count,
        kpis_missed=miss_count,
        overall_health=health,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
