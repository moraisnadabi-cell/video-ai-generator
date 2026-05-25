"""Adapts experiment parameters based on intermediate results."""
from __future__ import annotations
from dataclasses import dataclass

_EARLY_STOP_CONFIDENCE = 0.90
_PIVOT_FAILURE_RATE    = 0.70


@dataclass
class AdaptationDecision:
    action: str          # continue/early_stop/pivot/rollback
    reason: str
    adjusted_confidence: float
    suggested_variable: dict | None

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def adapt(
    experiments_run: int,
    success_count: int,
    failure_count: int,
    current_confidence: float,
    variables: list[dict],
    variable_index: int = 0,
) -> AdaptationDecision:
    total = experiments_run or 1
    failure_rate = failure_count / total

    if current_confidence >= _EARLY_STOP_CONFIDENCE:
        return AdaptationDecision(
            action="early_stop",
            reason=f"Confidence {current_confidence:.2f} exceeds early-stop threshold.",
            adjusted_confidence=current_confidence,
            suggested_variable=None,
        )

    if failure_rate >= _PIVOT_FAILURE_RATE and experiments_run >= 3:
        next_idx = (variable_index + 1) % max(1, len(variables))
        nxt = variables[next_idx] if variables else None
        return AdaptationDecision(
            action="pivot",
            reason=f"Failure rate {failure_rate:.0%} — switching variable.",
            adjusted_confidence=max(0.10, current_confidence - 0.05),
            suggested_variable=nxt,
        )

    if current_confidence < 0.25 and experiments_run >= 5:
        return AdaptationDecision(
            action="rollback",
            reason="Persistent low confidence — rolling back.",
            adjusted_confidence=current_confidence,
            suggested_variable=None,
        )

    return AdaptationDecision(
        action="continue",
        reason="Within normal parameters.",
        adjusted_confidence=current_confidence,
        suggested_variable=None,
    )
