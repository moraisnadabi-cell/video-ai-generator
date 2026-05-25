"""Validates causal claims before they are accepted as confirmed knowledge."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

_MIN_TEST_COUNT     = 2
_MIN_CONFIDENCE     = 0.60
_MAX_P_VALUE        = 0.05
_MIN_EFFECT_SIZE    = 0.15


@dataclass
class CausalValidationResult:
    validation_id: str
    hypothesis_id: str
    approved: bool
    reasons_rejected: list[str]
    confidence: float
    recommendation: str
    validated_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def validate(
    hypothesis_id: str,
    test_results: list[dict],
) -> CausalValidationResult:
    reasons: list[str] = []
    if len(test_results) < _MIN_TEST_COUNT:
        reasons.append(f"Insufficient tests: {len(test_results)} < {_MIN_TEST_COUNT} required.")

    if test_results:
        avg_conf = sum(t.get("confidence", 0) for t in test_results) / len(test_results)
        avg_p    = sum(t.get("p_value", 1.0) for t in test_results) / len(test_results)
        avg_size = sum(t.get("effect_size", 0) for t in test_results) / len(test_results)

        if avg_conf < _MIN_CONFIDENCE:
            reasons.append(f"Avg confidence {avg_conf:.3f} < {_MIN_CONFIDENCE}.")
        if avg_p > _MAX_P_VALUE:
            reasons.append(f"Avg p_value {avg_p:.4f} > {_MAX_P_VALUE}.")
        if avg_size < _MIN_EFFECT_SIZE:
            reasons.append(f"Avg effect_size {avg_size:.3f} < {_MIN_EFFECT_SIZE}.")
    else:
        avg_conf = 0.0

    approved = len(reasons) == 0
    recommendation = "Accept causal claim." if approved else "Reject — run additional tests."

    return CausalValidationResult(
        validation_id=str(uuid.uuid4()),
        hypothesis_id=hypothesis_id,
        approved=approved,
        reasons_rejected=reasons,
        confidence=round(avg_conf if test_results else 0.0, 3),
        recommendation=recommendation,
        validated_at=datetime.now(timezone.utc).isoformat(),
    )
