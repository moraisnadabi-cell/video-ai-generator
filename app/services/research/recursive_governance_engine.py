"""Governs recursive research operations — enforces depth and scope limits."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

_MAX_RECURSIVE_DEPTH  = 6
_MAX_CAMPAIGN_COUNT   = 20
_MIN_FALSIFICATION_RATE = 0.05


@dataclass
class GovernanceViolation:
    violation_id: str
    rule: str
    description: str
    severity: float
    remediation: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class RecursiveGovernanceReport:
    report_id: str
    violations: list[GovernanceViolation]
    compliant: bool
    risk_level: str
    created_at: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "compliant": self.compliant,
            "violation_count": len(self.violations),
            "risk_level": self.risk_level,
            "created_at": self.created_at,
            "violations": [v.to_dict() for v in self.violations],
        }


def assess(
    max_depth_in_use: int,
    active_campaign_count: int,
    falsification_rate: float,
) -> RecursiveGovernanceReport:
    violations: list[GovernanceViolation] = []

    if max_depth_in_use > _MAX_RECURSIVE_DEPTH:
        violations.append(GovernanceViolation(
            violation_id=str(uuid.uuid4()),
            rule="max_recursive_depth",
            description=f"Recursive depth {max_depth_in_use} exceeds limit {_MAX_RECURSIVE_DEPTH}.",
            severity=0.85,
            remediation="Reduce branching factor or max_depth parameter.",
        ))

    if active_campaign_count > _MAX_CAMPAIGN_COUNT:
        violations.append(GovernanceViolation(
            violation_id=str(uuid.uuid4()),
            rule="max_campaign_count",
            description=f"{active_campaign_count} active campaigns exceed limit {_MAX_CAMPAIGN_COUNT}.",
            severity=0.70,
            remediation="Complete or archive existing campaigns before launching new ones.",
        ))

    if falsification_rate < _MIN_FALSIFICATION_RATE:
        violations.append(GovernanceViolation(
            violation_id=str(uuid.uuid4()),
            rule="min_falsification_rate",
            description=f"Falsification rate {falsification_rate:.2%} is below minimum {_MIN_FALSIFICATION_RATE:.0%} — may indicate confirmation bias.",
            severity=0.60,
            remediation="Introduce adversarial test designs.",
        ))

    risk = "none"
    if violations:
        max_sev = max(v.severity for v in violations)
        risk = "critical" if max_sev >= 0.80 else ("high" if max_sev >= 0.65 else "medium")

    return RecursiveGovernanceReport(
        report_id=str(uuid.uuid4()),
        violations=violations,
        compliant=len(violations) == 0,
        risk_level=risk,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
