"""Safety guardrails for experiment execution."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

_MAX_CONCURRENT_EXPERIMENTS = 10
_MAX_DURATION_MS = 30_000
_MIN_CONFIDENCE_TO_PROCEED = 0.20
_ROLLBACK_RATE_THRESHOLD = 0.30


@dataclass
class GuardrailCheck:
    check_id: str
    passed: bool
    rule: str
    value: float
    threshold: float
    action: str  # allow/warn/block

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class ExperimentGuardrailReport:
    report_id: str
    all_passed: bool
    blocked: bool
    checks: list[GuardrailCheck]
    created_at: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "all_passed": self.all_passed,
            "blocked": self.blocked,
            "created_at": self.created_at,
            "checks": [c.to_dict() for c in self.checks],
        }


def check(
    concurrent_count: int,
    avg_duration_ms: float,
    current_confidence: float,
    rollback_rate: float,
) -> ExperimentGuardrailReport:
    checks: list[GuardrailCheck] = []

    checks.append(GuardrailCheck(
        check_id=str(uuid.uuid4()), rule="max_concurrent",
        passed=concurrent_count <= _MAX_CONCURRENT_EXPERIMENTS,
        value=concurrent_count, threshold=_MAX_CONCURRENT_EXPERIMENTS,
        action="block" if concurrent_count > _MAX_CONCURRENT_EXPERIMENTS else "allow",
    ))

    checks.append(GuardrailCheck(
        check_id=str(uuid.uuid4()), rule="max_duration_ms",
        passed=avg_duration_ms <= _MAX_DURATION_MS,
        value=avg_duration_ms, threshold=_MAX_DURATION_MS,
        action="warn" if avg_duration_ms > _MAX_DURATION_MS else "allow",
    ))

    checks.append(GuardrailCheck(
        check_id=str(uuid.uuid4()), rule="min_confidence",
        passed=current_confidence >= _MIN_CONFIDENCE_TO_PROCEED,
        value=current_confidence, threshold=_MIN_CONFIDENCE_TO_PROCEED,
        action="block" if current_confidence < _MIN_CONFIDENCE_TO_PROCEED else "allow",
    ))

    checks.append(GuardrailCheck(
        check_id=str(uuid.uuid4()), rule="rollback_rate",
        passed=rollback_rate <= _ROLLBACK_RATE_THRESHOLD,
        value=rollback_rate, threshold=_ROLLBACK_RATE_THRESHOLD,
        action="warn" if rollback_rate > _ROLLBACK_RATE_THRESHOLD else "allow",
    ))

    blocked = any(c.action == "block" and not c.passed for c in checks)
    all_passed = all(c.passed for c in checks)

    return ExperimentGuardrailReport(
        report_id=str(uuid.uuid4()),
        all_passed=all_passed,
        blocked=blocked,
        checks=checks,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
