"""
Economy Simulation Suite — Phase 16.
Master simulation runner: executes all economy simulation modules
and produces a combined system-health report.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.services.economy import negotiation_simulator      as _nsim
from app.services.economy import scarcity_simulation_engine as _ssim

logger = logging.getLogger(__name__)


@dataclass
class EconomySimReport:
    suite_id:           str
    negotiation_sim:    Dict[str, Any]
    scarcity_sim:       Dict[str, Any]
    total_passed:       int
    total_failed:       int
    overall_health:     float
    critical_findings:  List[str]
    recommendations:    List[str]
    duration_ms:        float
    explanation:        str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "suite_id":          self.suite_id,
            "negotiation_sim":   self.negotiation_sim,
            "scarcity_sim":      self.scarcity_sim,
            "total_passed":      self.total_passed,
            "total_failed":      self.total_failed,
            "overall_health":    round(self.overall_health, 3),
            "critical_findings": self.critical_findings,
            "recommendations":   self.recommendations,
            "duration_ms":       round(self.duration_ms, 1),
            "explanation":       self.explanation,
        }


def run_suite(
    seed:    int  = 42,
    context: Optional[Dict[str, Any]] = None,
) -> EconomySimReport:
    start = time.time()

    neg_report  = _nsim.run(seed=seed)
    scar_report = _ssim.run(seed=seed, context=context)

    total_passed = neg_report.passed + scar_report.passed
    total_tests  = (len(neg_report.scenarios) +
                    len(scar_report.results))
    total_failed = neg_report.failed + scar_report.failed

    health = total_passed / max(total_tests, 1)

    # Critical findings
    findings: List[str] = []
    if neg_report.failed > 0:
        findings.append(f"{neg_report.failed} negotiation scenario(s) failed.")
    if scar_report.failed > 0:
        findings.append(f"{scar_report.failed} scarcity scenario(s) failed.")
    if scar_report.worst_case:
        worst_r = next((r for r in scar_report.results
                        if r.scenario.name == scar_report.worst_case), None)
        if worst_r and worst_r.satisfaction < 0.30:
            findings.append(f"Critical scarcity in '{scar_report.worst_case}': "
                            f"satisfaction={worst_r.satisfaction:.1%}.")

    recs: List[str] = []
    if health < 0.70:
        recs.append("Review protocol settings — overall health below threshold.")
    if scar_report.worst_case:
        recs.append(f"Prepare emergency playbook for '{scar_report.worst_case}' scenario.")
    if not recs:
        recs.append("Economy simulation suite passed. No critical actions required.")

    return EconomySimReport(
        suite_id=f"suite_{uuid.uuid4().hex[:10]}",
        negotiation_sim=neg_report.to_dict(),
        scarcity_sim=scar_report.to_dict(),
        total_passed=total_passed,
        total_failed=total_failed,
        overall_health=health,
        critical_findings=findings,
        recommendations=recs,
        duration_ms=(time.time() - start) * 1000.0,
        explanation=(f"Economy simulation suite complete. "
                     f"{total_passed}/{total_tests} tests passed. "
                     f"Health: {health:.1%}."),
    )
