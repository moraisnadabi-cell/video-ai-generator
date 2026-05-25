"""
Consensus Evolution Engine — adaptive consensus weighting recalibration.

Evolves the influence weights of each consensus source over time based on
accuracy signals, conflict history, and strategic alignment. Produces
rollback-safe calibration plans with bounded weight deltas.

Design:
  - Pure function: no DB access
  - Bounded: weight deltas capped at _MAX_WEIGHT_DELTA per cycle
  - Rollback-safe: original weights always preserved
  - Uncertainty-aware: high-conflict states suppress aggressive recalibration
  - Explainable: every weight change includes rationale
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_WEIGHT_DELTA      = 0.15    # max change to any single source weight per cycle
_MIN_WEIGHT            = 0.10    # floor for any consensus source weight
_MAX_WEIGHT            = 1.00    # ceiling
_MIN_CONFIDENCE_GATE   = 0.40    # block calibration below this
_HIGH_CONFLICT_SUPPRESS = 0.50   # scale delta down by this much under high conflict
_MIN_IMPROVEMENT       = 0.02    # suppress calibration if estimated improvement < 2%

# Source hierarchy (matches Phase 12 meta_consensus)
_SOURCE_HIERARCHY = [
    "cognitive_orchestrator",
    "operations",
    "realtime",
    "predictive",
    "strategy",
]

_BASELINE_WEIGHTS: Dict[str, float] = {
    "cognitive_orchestrator": 1.00,
    "operations":             0.85,
    "realtime":               0.70,
    "predictive":             0.55,
    "strategy":               0.40,
}


@dataclass
class WeightCalibration:
    source:           str
    current_weight:   float
    proposed_weight:  float
    delta:            float
    rationale:        str
    safe_to_apply:    bool
    rollback_weight:  float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source":          self.source,
            "current_weight":  round(self.current_weight, 3),
            "proposed_weight": round(self.proposed_weight, 3),
            "delta":           round(self.delta, 3),
            "rationale":       self.rationale,
            "safe_to_apply":   self.safe_to_apply,
            "rollback_weight": round(self.rollback_weight, 3),
        }


@dataclass
class ConsensusEvolution:
    evolution_id:               str
    channel_id:                 str
    platform:                   str
    calibrations:               List[WeightCalibration] = field(default_factory=list)
    current_weights:            Dict[str, float] = field(default_factory=dict)
    proposed_weights:           Dict[str, float] = field(default_factory=dict)
    conflict_reduction_estimate: float = 0.0
    applied_calibrations:       int = 0
    suppressed_calibrations:    int = 0
    uncertainty_flag:           bool = False
    confidence:                 float = 0.0
    rollback_available:         bool = True
    explanation:                str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "evolution_id":               self.evolution_id,
            "channel_id":                 self.channel_id,
            "platform":                   self.platform,
            "calibrations":               [c.to_dict() for c in self.calibrations],
            "current_weights":            {k: round(v, 3) for k, v in self.current_weights.items()},
            "proposed_weights":           {k: round(v, 3) for k, v in self.proposed_weights.items()},
            "conflict_reduction_estimate": round(self.conflict_reduction_estimate, 3),
            "applied_calibrations":       self.applied_calibrations,
            "suppressed_calibrations":    self.suppressed_calibrations,
            "uncertainty_flag":           self.uncertainty_flag,
            "confidence":                 round(self.confidence, 3),
            "rollback_available":         self.rollback_available,
            "explanation":                self.explanation,
        }


# ── Calibration logic ─────────────────────────────────────────────────────────

def _compute_delta(
    source: str,
    current: float,
    conflict_count: int,
    accuracy_signal: float,    # 0–1: how accurate this source has been
    confidence: float,
) -> float:
    """Compute bounded weight delta for a consensus source."""
    # Base: push weight toward accuracy signal
    raw_delta = (accuracy_signal - current) * 0.30

    # Suppress under high conflict
    if conflict_count >= 3:
        raw_delta *= _HIGH_CONFLICT_SUPPRESS

    # Confidence gate scaling
    if confidence < _MIN_CONFIDENCE_GATE:
        raw_delta = 0.0

    # Cap magnitude
    return max(-_MAX_WEIGHT_DELTA, min(raw_delta, _MAX_WEIGHT_DELTA))


def _accuracy_signal(source: str, ctx: Dict[str, Any]) -> float:
    """Estimate per-source accuracy from context signals."""
    health = ctx.get("health_score", 1.0)
    base   = ctx.get("base_confidence", 0.60)

    signals: Dict[str, float] = {
        "cognitive_orchestrator": min(base + 0.10, 1.0),
        "operations":             min(health + 0.05, 1.0),
        "realtime":               base,
        "predictive":             max(base - 0.05, 0.0),
        "strategy":               max(base - 0.10, 0.0),
    }
    return signals.get(source, base)


# ── Public API ─────────────────────────────────────────────────────────────────

def evolve(
    channel_id: str,
    platform: str,
    context: Optional[Dict[str, Any]] = None,
    conflict_history: Optional[List[int]] = None,
    current_weights: Optional[Dict[str, float]] = None,
) -> ConsensusEvolution:
    """
    Evolve consensus source weights based on performance signals.
    Returns ConsensusEvolution (pure, no DB writes).

    Args:
        conflict_history: list of conflict counts from recent cycles
        current_weights:  override default baseline weights
    """
    evolution_id = str(uuid.uuid4())[:8]
    ctx     = context or {}
    conf    = ctx.get("base_confidence", 0.60)
    weights = current_weights or _BASELINE_WEIGHTS.copy()
    recent_conflicts = sum(conflict_history or [0])
    uncertainty = conf < 0.45 or recent_conflicts >= 5

    calibrations: List[WeightCalibration] = []
    proposed: Dict[str, float] = {}
    applied = suppressed = 0

    for source in _SOURCE_HIERARCHY:
        current = weights.get(source, _BASELINE_WEIGHTS.get(source, 0.50))
        accuracy = _accuracy_signal(source, ctx)
        delta    = _compute_delta(source, current, recent_conflicts, accuracy, conf)
        new_w    = max(_MIN_WEIGHT, min(current + delta, _MAX_WEIGHT))
        improvement = abs(delta)
        safe = improvement >= _MIN_IMPROVEMENT and conf >= _MIN_CONFIDENCE_GATE

        if safe:
            applied += 1
        else:
            suppressed += 1
            new_w = current  # no change if suppressed

        proposed[source] = new_w
        calibrations.append(WeightCalibration(
            source=source,
            current_weight=current,
            proposed_weight=new_w,
            delta=round(delta if safe else 0.0, 4),
            rationale=(
                f"Accuracy signal={accuracy:.0%}, current weight={current:.2f}. "
                + (f"Adjust by {delta:+.3f} to align weights with observed accuracy."
                   if safe else f"Suppressed: improvement {improvement:.3f} < {_MIN_IMPROVEMENT} or confidence too low.")
            ),
            safe_to_apply=safe,
            rollback_weight=current,
        ))

    # Estimate conflict reduction: more balanced weights → lower divergence
    weight_variance = sum((v - 0.65) ** 2 for v in proposed.values()) / len(proposed)
    conflict_reduction = max(0.0, min(0.30 - weight_variance, 0.25))

    logger.debug(
        "[ConsensusEvolution] id=%s channel=%s applied=%d suppressed=%d uncertainty=%s",
        evolution_id, channel_id, applied, suppressed, uncertainty,
    )

    return ConsensusEvolution(
        evolution_id=evolution_id,
        channel_id=channel_id,
        platform=platform,
        calibrations=calibrations,
        current_weights={k: round(v, 3) for k, v in weights.items() if k in _SOURCE_HIERARCHY},
        proposed_weights={k: round(v, 3) for k, v in proposed.items()},
        conflict_reduction_estimate=round(conflict_reduction, 3),
        applied_calibrations=applied,
        suppressed_calibrations=suppressed,
        uncertainty_flag=uncertainty,
        confidence=round(conf, 3),
        rollback_available=True,
        explanation=(
            f"Consensus evolution {evolution_id}: "
            f"{applied} calibration(s) applied, {suppressed} suppressed. "
            f"Est. conflict reduction: {conflict_reduction:.0%}. "
            + ("UNCERTAINTY FLAG: weights may be unreliable." if uncertainty else
               f"Proposed weights span [{min(proposed.values()):.2f}, {max(proposed.values()):.2f}].")
        ),
    )
