"""
ROI Evaluator — Phase 16.
Computes Return on Investment for cognitive compute decisions.
Tracks predicted vs actual ROI, surfaces underperforming investments,
and recommends reallocation based on ROI efficiency.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_ROI_EXCELLENT   = 2.00   # actual/predicted ≥ 2.0
_ROI_GOOD        = 1.20
_ROI_ACCEPTABLE  = 0.80
_ROI_POOR        = 0.50


@dataclass
class ROIRecord:
    record_id:       str
    investment_id:   str
    agent_id:        str
    resource_type:   str
    cost:            float
    predicted_value: float
    actual_value:    float
    roi:             float          # (actual - cost) / cost
    roi_ratio:       float          # actual / predicted
    grade:           str            # excellent / good / acceptable / poor / negative
    recommendation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "record_id":       self.record_id,
            "investment_id":   self.investment_id,
            "agent_id":        self.agent_id,
            "resource_type":   self.resource_type,
            "cost":            round(self.cost, 4),
            "predicted_value": round(self.predicted_value, 4),
            "actual_value":    round(self.actual_value, 4),
            "roi":             round(self.roi, 4),
            "roi_ratio":       round(self.roi_ratio, 3),
            "grade":           self.grade,
            "recommendation":  self.recommendation,
        }


@dataclass
class ROIReport:
    report_id:      str
    records:        List[ROIRecord]
    avg_roi:        float
    avg_roi_ratio:  float
    excellent_count: int
    poor_count:     int
    total_invested: float
    total_returned: float
    net_gain:       float
    explanation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":       self.report_id,
            "records":         [r.to_dict() for r in self.records],
            "avg_roi":         round(self.avg_roi, 4),
            "avg_roi_ratio":   round(self.avg_roi_ratio, 3),
            "excellent_count": self.excellent_count,
            "poor_count":      self.poor_count,
            "total_invested":  round(self.total_invested, 3),
            "total_returned":  round(self.total_returned, 3),
            "net_gain":        round(self.net_gain, 3),
            "explanation":     self.explanation,
        }


def evaluate(
    investments: List[Dict[str, Any]],
    context:     Optional[Dict[str, Any]] = None,
) -> ROIReport:
    """
    investments: list of dicts with:
        investment_id, agent_id, resource_type,
        cost, predicted_value, actual_value
    """
    records: List[ROIRecord] = []
    total_cost = total_return = 0.0
    excellent = poor = 0

    for inv in investments:
        cost  = float(inv.get("cost", 0.0))
        pred  = float(inv.get("predicted_value", 0.0))
        actual = float(inv.get("actual_value", 0.0))

        if cost <= 0:
            continue

        roi       = (actual - cost) / cost
        roi_ratio = actual / pred if pred > 0 else (1.0 if actual >= cost else 0.0)

        if roi_ratio >= _ROI_EXCELLENT:
            grade = "excellent"
            rec   = "Outperformed prediction. Increase allocation for this agent."
            excellent += 1
        elif roi_ratio >= _ROI_GOOD:
            grade = "good"
            rec   = "ROI on target. Maintain current allocation."
        elif roi_ratio >= _ROI_ACCEPTABLE:
            grade = "acceptable"
            rec   = "Slightly below prediction. Monitor closely."
        elif roi_ratio >= _ROI_POOR:
            grade = "poor"
            rec   = "Significantly underperforming. Reduce allocation."
            poor += 1
        else:
            grade = "negative"
            rec   = "Investment destroying value. Immediate reallocation advised."
            poor += 1

        total_cost   += cost
        total_return += actual
        records.append(ROIRecord(
            record_id=f"roi_{uuid.uuid4().hex[:8]}",
            investment_id=inv.get("investment_id", f"inv_{uuid.uuid4().hex[:6]}"),
            agent_id=inv.get("agent_id", "unknown"),
            resource_type=inv.get("resource_type", "cpu"),
            cost=cost, predicted_value=pred, actual_value=actual,
            roi=roi, roi_ratio=roi_ratio, grade=grade, recommendation=rec,
        ))

    avg_roi   = sum(r.roi for r in records) / max(len(records), 1)
    avg_ratio = sum(r.roi_ratio for r in records) / max(len(records), 1)
    net_gain  = total_return - total_cost

    notes = [f"Evaluated {len(records)} investment(s)."]
    if excellent > 0:
        notes.append(f"{excellent} outperforming.")
    if poor > 0:
        notes.append(f"{poor} poor/negative ROI — reallocation advised.")
    notes.append(f"Net gain: {net_gain:.2f}.")

    return ROIReport(
        report_id=f"roi_rpt_{uuid.uuid4().hex[:8]}",
        records=records,
        avg_roi=avg_roi,
        avg_roi_ratio=avg_ratio,
        excellent_count=excellent,
        poor_count=poor,
        total_invested=total_cost,
        total_returned=total_return,
        net_gain=net_gain,
        explanation=" ".join(notes),
    )
