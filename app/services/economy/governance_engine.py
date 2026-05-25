"""
Governance Engine — Phase 16.
Top-level economic governance orchestrator: runs guardrails,
fairness checks, anomaly detection, and produces a unified
governance assessment with enforced policy actions.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.services.economy import economic_guardrails    as _grd
from app.services.economy import fairness_controller    as _fair
from app.services.economy import anomaly_detection_engine as _anom

logger = logging.getLogger(__name__)


@dataclass
class GovernanceAssessment:
    assessment_id:    str
    guardrail_report: Dict[str, Any]
    fairness_report:  Dict[str, Any]
    anomaly_report:   Dict[str, Any]
    enforced_actions: List[str]
    policy_violations: int
    governance_score:  float    # 0=failed 1=compliant
    compliant:         bool
    explanation:       str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "assessment_id":    self.assessment_id,
            "guardrail_report": self.guardrail_report,
            "fairness_report":  self.fairness_report,
            "anomaly_report":   self.anomaly_report,
            "enforced_actions": self.enforced_actions,
            "policy_violations": self.policy_violations,
            "governance_score": round(self.governance_score, 3),
            "compliant":        self.compliant,
            "explanation":      self.explanation,
        }


def assess(
    allocations:       List[Dict[str, Any]],
    grants:            List[Dict[str, Any]],
    budgets:           List[Dict[str, Any]],
    spending_history:  Dict[str, List[float]],
    price_history:     Dict[str, List[float]],
    negotiation_pairs: List[Dict[str, Any]],
    flow_volumes:      Dict[str, float],
    system_util:       float = 0.70,
    context:           Optional[Dict[str, Any]] = None,
) -> GovernanceAssessment:
    grd_report  = _grd.check(allocations, budgets, system_util, context)
    fair_report = _fair.assess(grants, context)
    anom_report = _anom.detect(spending_history, price_history,
                                negotiation_pairs, flow_volumes, context)

    enforced: List[str] = []
    violations = 0

    # Enforced actions from guardrails
    for v in grd_report.violations:
        if v.severity == "block":
            enforced.append(v.action)
            violations += 1
        else:
            violations += 1

    # Fairness corrections
    if fair_report.fairness_level in ("severe", "concerning"):
        enforced.extend(fair_report.correction_hints[:2])
        violations += 1

    # Anomaly actions
    for a in anom_report.anomalies:
        if a.severity in ("critical", "high"):
            enforced.append(a.action)
            violations += 1 if a.severity == "critical" else 0

    score = max(0.0, 1.0 - violations * 0.10)
    compliant = violations == 0 and grd_report.system_safe

    notes = [f"{violations} policy violation(s)."]
    if not compliant:
        notes.append("Governance NON-COMPLIANT — enforcement actions triggered.")
    else:
        notes.append("Economy governance compliant.")

    return GovernanceAssessment(
        assessment_id=f"gov_{uuid.uuid4().hex[:10]}",
        guardrail_report=grd_report.to_dict(),
        fairness_report=fair_report.to_dict(),
        anomaly_report=anom_report.to_dict(),
        enforced_actions=enforced,
        policy_violations=violations,
        governance_score=round(score, 3),
        compliant=compliant,
        explanation=" ".join(notes),
    )
