"""
Adaptive Calibration Engine — dynamic threshold and sensitivity recalibrator.

Adjusts operational thresholds, scoring sensitivities, and strategic trigger
points in a bounded, rollback-safe manner. Every calibration delta is
constrained to prevent destabilizing operational behavior.

Design:
  - Pure function: no DB access
  - Bounded: all deltas clamped to per-parameter safe ranges
  - Rollback-safe: original values always preserved in calibration record
  - Confidence-gated: changes blocked below _MIN_CONFIDENCE_GATE
  - Explainable: each recalibration includes rationale and impact estimate
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MIN_CONFIDENCE_GATE = 0.40
_MIN_IMPROVEMENT     = 0.01    # suppress change if estimated improvement < 1%

# ── Bounded parameter registry ────────────────────────────────────────────────
# Each parameter: (default, min_allowed, max_allowed, max_delta_per_cycle)
_PARAM_BOUNDS: Dict[str, Tuple[float, float, float, float]] = {
    # Attention allocator
    "attention_threshold":      (0.35, 0.20, 0.60, 0.08),
    # Load balancer
    "overload_threshold":       (0.85, 0.65, 0.95, 0.05),
    "fairness_floor":           (0.05, 0.02, 0.15, 0.03),
    # Meta-consensus
    "min_consensus_confidence": (0.30, 0.15, 0.55, 0.05),
    "conflict_divergence_threshold": (0.30, 0.15, 0.50, 0.05),
    # Cognitive orchestrator
    "min_layer_confidence":     (0.30, 0.20, 0.50, 0.05),
    "overload_health_threshold": (0.80, 0.60, 0.92, 0.05),
    # Performance reflection
    "diminishing_return_threshold": (0.03, 0.01, 0.08, 0.02),
    # Emergent coordination
    "synergy_threshold":        (0.65, 0.45, 0.85, 0.08),
    "conflict_threshold":       (0.40, 0.25, 0.60, 0.08),
}


@dataclass
class ThresholdAdjustment:
    parameter:       str
    current_value:   float
    proposed_value:  float
    delta:           float
    min_bound:       float
    max_bound:       float
    rationale:       str
    safe_to_apply:   bool
    rollback_value:  float
    estimated_impact: str   # "increase_sensitivity" | "decrease_sensitivity" | "none"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parameter":        self.parameter,
            "current_value":    round(self.current_value, 4),
            "proposed_value":   round(self.proposed_value, 4),
            "delta":            round(self.delta, 4),
            "min_bound":        round(self.min_bound, 4),
            "max_bound":        round(self.max_bound, 4),
            "rationale":        self.rationale,
            "safe_to_apply":    self.safe_to_apply,
            "rollback_value":   round(self.rollback_value, 4),
            "estimated_impact": self.estimated_impact,
        }


@dataclass
class CalibrationPlan:
    calibration_id:     str
    channel_id:         str
    platform:           str
    adjustments:        List[ThresholdAdjustment] = field(default_factory=list)
    applied_count:      int = 0
    suppressed_count:   int = 0
    rollback_state:     Dict[str, float] = field(default_factory=dict)
    overall_sensitivity_shift: str = "none"   # tighter | looser | balanced | none
    confidence:         float = 0.0
    explanation:        str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "calibration_id":          self.calibration_id,
            "channel_id":              self.channel_id,
            "platform":                self.platform,
            "adjustments":             [a.to_dict() for a in self.adjustments],
            "applied_count":           self.applied_count,
            "suppressed_count":        self.suppressed_count,
            "rollback_state":          {k: round(v, 4) for k, v in self.rollback_state.items()},
            "overall_sensitivity_shift": self.overall_sensitivity_shift,
            "confidence":              round(self.confidence, 3),
            "explanation":             self.explanation,
        }


# ── Calibration logic ─────────────────────────────────────────────────────────

def _desired_value(
    param: str,
    default: float,
    ctx: Dict[str, Any],
) -> float:
    """Compute desired threshold value from context signals."""
    health  = ctx.get("health_score", 1.0)
    urgency = ctx.get("urgency", "low")
    load    = ctx.get("cognitive_load", 0.0)
    noise   = ctx.get("noise_ratio", 0.0)

    rules: Dict[str, float] = {
        # Under noise, raise attention threshold to filter more
        "attention_threshold":       default + noise * 0.15,
        # Under high load, raise overload trigger to reduce false-positives
        "overload_threshold":        default + (load - 0.5) * 0.08,
        # Under high urgency, lower consensus confidence to accept more signals
        "min_consensus_confidence":  default - (0.05 if urgency in ("high", "critical") else 0.0),
        # Healthy systems: allow lower conflict divergence tolerance (more strict)
        "conflict_divergence_threshold": default - (0.05 if health > 0.85 else 0.0),
        # Under high load, raise min layer confidence to keep only reliable layers
        "min_layer_confidence":      default + (0.05 if load > 0.75 else 0.0),
        # Low health → lower overload threshold (trigger earlier)
        "overload_health_threshold": default - (0.05 if health < 0.65 else 0.0),
    }
    return rules.get(param, default)


def _impact_label(delta: float) -> str:
    if delta > 0.01:
        return "increase_sensitivity"
    if delta < -0.01:
        return "decrease_sensitivity"
    return "none"


# ── Public API ─────────────────────────────────────────────────────────────────

def calibrate(
    channel_id: str,
    platform: str,
    context: Optional[Dict[str, Any]] = None,
    current_values: Optional[Dict[str, float]] = None,
) -> CalibrationPlan:
    """
    Compute bounded threshold adjustments for all calibrated parameters.
    Returns CalibrationPlan (pure, no DB writes).

    Args:
        current_values: override default values for specific parameters
    """
    calibration_id = str(uuid.uuid4())[:8]
    ctx    = context or {}
    conf   = ctx.get("base_confidence", 0.60)
    overrides = current_values or {}

    adjustments: List[ThresholdAdjustment] = []
    rollback: Dict[str, float] = {}
    applied = suppressed = 0

    for param, (default, p_min, p_max, max_delta) in _PARAM_BOUNDS.items():
        current = overrides.get(param, default)
        desired = _desired_value(param, default, ctx)

        # Clamp delta to per-parameter max and global bounds
        raw_delta = desired - current
        clamped   = max(-max_delta, min(raw_delta, max_delta))
        proposed  = max(p_min, min(current + clamped, p_max))
        actual_delta = proposed - current

        safe = (
            abs(actual_delta) >= _MIN_IMPROVEMENT
            and conf >= _MIN_CONFIDENCE_GATE
        )

        if safe:
            applied += 1
        else:
            suppressed += 1
            proposed = current
            actual_delta = 0.0

        rollback[param] = current
        adjustments.append(ThresholdAdjustment(
            parameter=param,
            current_value=current,
            proposed_value=proposed,
            delta=round(actual_delta, 5),
            min_bound=p_min,
            max_bound=p_max,
            rationale=(
                f"Context signals suggest {param} should shift from {current:.3f} "
                f"toward {desired:.3f}. "
                + (f"Applying bounded delta {actual_delta:+.4f}."
                   if safe else f"Suppressed: delta {abs(actual_delta):.4f} < min {_MIN_IMPROVEMENT}.")
            ),
            safe_to_apply=safe,
            rollback_value=current,
            estimated_impact=_impact_label(actual_delta),
        ))

    # Overall shift direction
    positive = sum(1 for a in adjustments if a.delta > 0)
    negative = sum(1 for a in adjustments if a.delta < 0)
    if positive > negative * 1.5:
        shift = "tighter"
    elif negative > positive * 1.5:
        shift = "looser"
    elif applied > 0:
        shift = "balanced"
    else:
        shift = "none"

    logger.debug(
        "[AdaptiveCalibration] id=%s channel=%s applied=%d suppressed=%d shift=%s",
        calibration_id, channel_id, applied, suppressed, shift,
    )

    return CalibrationPlan(
        calibration_id=calibration_id,
        channel_id=channel_id,
        platform=platform,
        adjustments=adjustments,
        applied_count=applied,
        suppressed_count=suppressed,
        rollback_state=rollback,
        overall_sensitivity_shift=shift,
        confidence=round(conf, 3),
        explanation=(
            f"Adaptive calibration {calibration_id}: "
            f"{applied}/{len(adjustments)} threshold(s) adjusted "
            f"({suppressed} suppressed). "
            f"Overall sensitivity direction: {shift}."
        ),
    )
