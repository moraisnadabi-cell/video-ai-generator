"""Runs diagnostics on experiment campaigns to detect anomalies."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class DiagnosticIssue:
    issue_type: str
    description: str
    severity: float
    recommendation: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class ExperimentationDiagnosticsReport:
    campaign_count: int
    total_experiments: int
    overall_success_rate: float
    issues: list[DiagnosticIssue]
    health: str  # healthy/degraded/critical

    def to_dict(self) -> dict:
        return {
            "campaign_count": self.campaign_count,
            "total_experiments": self.total_experiments,
            "overall_success_rate": self.overall_success_rate,
            "issue_count": len(self.issues),
            "health": self.health,
            "issues": [i.to_dict() for i in self.issues],
        }


def diagnose(campaigns: list[dict], experiments: list[dict]) -> ExperimentationDiagnosticsReport:
    issues: list[DiagnosticIssue] = []
    total_exp = len(experiments)
    success_count = sum(1 for e in experiments if e.get("outcome") == "success")
    sr = round(success_count / max(1, total_exp), 3)

    if sr < 0.40:
        issues.append(DiagnosticIssue(
            issue_type="low_success_rate",
            description=f"Success rate {sr:.0%} is below acceptable threshold (40%).",
            severity=0.80,
            recommendation="Review hypothesis quality and experiment conditions.",
        ))

    rollbacks = sum(1 for e in experiments if e.get("outcome") == "rollback")
    if rollbacks >= 3:
        issues.append(DiagnosticIssue(
            issue_type="high_rollback_rate",
            description=f"{rollbacks} rollbacks detected — potential instability.",
            severity=0.70,
            recommendation="Strengthen rollback conditions and state validation.",
        ))

    stale = [c for c in campaigns if c.get("status") == "active" and c.get("experiments_run", 0) == 0]
    if stale:
        issues.append(DiagnosticIssue(
            issue_type="stale_campaigns",
            description=f"{len(stale)} active campaigns with zero experiments run.",
            severity=0.50,
            recommendation="Trigger campaign scheduler or check worker health.",
        ))

    if issues:
        max_sev = max(i.severity for i in issues)
        health = "critical" if max_sev >= 0.75 else "degraded"
    else:
        health = "healthy"

    return ExperimentationDiagnosticsReport(
        campaign_count=len(campaigns),
        total_experiments=total_exp,
        overall_success_rate=sr,
        issues=issues,
        health=health,
    )
