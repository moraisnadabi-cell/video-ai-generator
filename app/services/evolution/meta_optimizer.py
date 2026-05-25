"""
Meta-Optimization Engine — evaluates and refines optimization system effectiveness.

Scores each intelligence sub-system, identifies weak optimization behaviors,
and proposes controlled refinements to coordination weights.

Design:
  - Pure function: no DB access
  - Confidence-gated: mutations blocked below _MIN_CONFIDENCE_GATE
  - Bounded refinements: weight deltas capped at _MAX_WEIGHT_DELTA
  - Explainable: every score and refinement action is reasoned
  - Replay-safe: deterministic given the same input
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants (Part 12) ────────────────────────────────────────────────
_MIN_CONFIDENCE_GATE  = 0.40    # block mutations below this confidence
_MAX_WEIGHT_DELTA     = 0.20    # max coordination weight change per cycle
_WEAK_SCORE_THRESHOLD = 0.55    # systems below this are flagged as weak
_STRONG_SCORE_THRESHOLD = 0.80  # systems above this are flagged as strong

# Sub-system names and their baseline weights in the coordination stack
_SYSTEMS = [
    "realtime_cognitive",
    "predictive_forecast",
    "strategy_planning",
    "operations_queue",
    "adaptive_learning",
    "recommendation_gen",
    "viral_intelligence",
    "audience_prediction",
]

_BASELINE_WEIGHTS: Dict[str, float] = {
    "realtime_cognitive":   1.00,
    "predictive_forecast":  0.85,
    "strategy_planning":    0.75,
    "operations_queue":     0.90,
    "adaptive_learning":    0.70,
    "recommendation_gen":   0.65,
    "viral_intelligence":   0.60,
    "audience_prediction":  0.55,
}


@dataclass
class SystemScore:
    system:       str
    score:        float        # 0–1 effectiveness score
    delta:        float        # change vs baseline weight
    is_weak:      bool
    is_strong:    bool
    rationale:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "system":    self.system,
            "score":     round(self.score, 3),
            "delta":     round(self.delta, 3),
            "is_weak":   self.is_weak,
            "is_strong": self.is_strong,
            "rationale": self.rationale,
        }


@dataclass
class RefinementAction:
    action_id:   str
    target:      str
    action_type: str        # boost | dampen | rebalance | observe
    current_weight: float
    proposed_weight: float
    delta:       float
    rationale:   str
    safe_to_apply: bool
    rollback_weight: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_id":        self.action_id,
            "target":           self.target,
            "action_type":      self.action_type,
            "current_weight":   round(self.current_weight, 3),
            "proposed_weight":  round(self.proposed_weight, 3),
            "delta":            round(self.delta, 3),
            "rationale":        self.rationale,
            "safe_to_apply":    self.safe_to_apply,
            "rollback_weight":  round(self.rollback_weight, 3),
        }


@dataclass
class MetaOptimizationReport:
    report_id:          str
    channel_id:         str
    platform:           str
    system_scores:      List[SystemScore] = field(default_factory=list)
    refinement_actions: List[RefinementAction] = field(default_factory=list)
    weak_systems:       List[str] = field(default_factory=list)
    strong_systems:     List[str] = field(default_factory=list)
    overall_score:      float = 0.0
    efficiency_delta:   float = 0.0    # vs previous cycle baseline
    confidence:         float = 0.0
    mutations_blocked:  int = 0        # blocked by confidence gate
    explanation:        str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":          self.report_id,
            "channel_id":         self.channel_id,
            "platform":           self.platform,
            "system_scores":      [s.to_dict() for s in self.system_scores],
            "refinement_actions": [a.to_dict() for a in self.refinement_actions],
            "weak_systems":       self.weak_systems,
            "strong_systems":     self.strong_systems,
            "overall_score":      round(self.overall_score, 3),
            "efficiency_delta":   round(self.efficiency_delta, 3),
            "confidence":         round(self.confidence, 3),
            "mutations_blocked":  self.mutations_blocked,
            "explanation":        self.explanation,
        }


# ── Scoring ───────────────────────────────────────────────────────────────────

def _score_system(system: str, ctx: Dict[str, Any]) -> float:
    """Derive effectiveness score from context signals."""
    base = ctx.get("base_confidence", 0.60)
    health = ctx.get("health_score", 1.0)
    urgency = ctx.get("urgency", "low")
    velocity = ctx.get("growth_velocity", "steady")

    adjustments: Dict[str, float] = {
        "realtime_cognitive":  0.10 if health > 0.80 else -0.10,
        "predictive_forecast": 0.08 if velocity == "accelerating" else 0.0,
        "strategy_planning":   0.05 if urgency == "low" else -0.05,
        "operations_queue":    0.12 if health > 0.85 else -0.15,
        "adaptive_learning":   0.05,
        "recommendation_gen":  0.03,
        "viral_intelligence":  0.10 * ctx.get("viral_probability", 0.0),
        "audience_prediction": 0.05 if ctx.get("data_quality_score", 0.5) > 0.7 else -0.05,
    }
    return max(0.0, min(base + adjustments.get(system, 0.0), 1.0))


_action_counter = 0

def _aid() -> str:
    global _action_counter
    _action_counter += 1
    return f"ra_{_action_counter:04d}"


def _build_refinement(
    system: str,
    score: float,
    current_weight: float,
    confidence: float,
) -> RefinementAction:
    if score < _WEAK_SCORE_THRESHOLD:
        # Dampen underperforming systems
        delta = -min(abs(current_weight - score) * 0.30, _MAX_WEIGHT_DELTA)
        action_type = "dampen"
        rationale = (
            f"{system} effectiveness score {score:.0%} is below threshold {_WEAK_SCORE_THRESHOLD:.0%}. "
            "Reducing coordination weight to match observed output quality."
        )
    elif score > _STRONG_SCORE_THRESHOLD:
        # Boost high-performing systems
        delta = min((score - current_weight) * 0.25, _MAX_WEIGHT_DELTA)
        action_type = "boost"
        rationale = (
            f"{system} effectiveness score {score:.0%} exceeds strong threshold {_STRONG_SCORE_THRESHOLD:.0%}. "
            "Increasing coordination weight to leverage demonstrated performance."
        )
    else:
        delta = 0.0
        action_type = "observe"
        rationale = f"{system} performance is within normal operating range ({score:.0%}). No adjustment needed."

    proposed = max(0.10, min(current_weight + delta, 1.0))
    safe = confidence >= _MIN_CONFIDENCE_GATE and abs(delta) > 0.0

    return RefinementAction(
        action_id=_aid(),
        target=system,
        action_type=action_type,
        current_weight=current_weight,
        proposed_weight=proposed,
        delta=round(delta, 4),
        rationale=rationale,
        safe_to_apply=safe,
        rollback_weight=current_weight,
    )


# ── Public API ─────────────────────────────────────────────────────────────────

def evaluate(
    channel_id: str,
    platform: str,
    context: Optional[Dict[str, Any]] = None,
    previous_scores: Optional[Dict[str, float]] = None,
) -> MetaOptimizationReport:
    """
    Evaluate optimization system effectiveness and produce refinement actions.
    Returns MetaOptimizationReport (pure, no DB writes).

    Args:
        context: current intelligence signals
        previous_scores: system scores from prior cycle for efficiency delta
    """
    report_id = str(uuid.uuid4())[:8]
    ctx = context or {}
    prev = previous_scores or {}
    confidence = ctx.get("base_confidence", 0.60)

    scores: List[SystemScore] = []
    actions: List[RefinementAction] = []
    blocked = 0

    for system in _SYSTEMS:
        score = _score_system(system, ctx)
        current_w = _BASELINE_WEIGHTS.get(system, 0.60)
        action = _build_refinement(system, score, current_w, confidence)

        if action.action_type != "observe" and not action.safe_to_apply:
            blocked += 1

        scores.append(SystemScore(
            system=system,
            score=score,
            delta=score - current_w,
            is_weak=score < _WEAK_SCORE_THRESHOLD,
            is_strong=score > _STRONG_SCORE_THRESHOLD,
            rationale=action.rationale,
        ))
        actions.append(action)

    overall = sum(s.score for s in scores) / len(scores) if scores else 0.0
    weak    = [s.system for s in scores if s.is_weak]
    strong  = [s.system for s in scores if s.is_strong]

    # Efficiency delta vs previous cycle
    if prev:
        prev_avg = sum(prev.values()) / len(prev)
        efficiency_delta = overall - prev_avg
    else:
        efficiency_delta = 0.0

    logger.debug(
        "[MetaOptimizer] report=%s channel=%s overall=%.2f weak=%d strong=%d blocked=%d",
        report_id, channel_id, overall, len(weak), len(strong), blocked,
    )

    return MetaOptimizationReport(
        report_id=report_id,
        channel_id=channel_id,
        platform=platform,
        system_scores=scores,
        refinement_actions=actions,
        weak_systems=weak,
        strong_systems=strong,
        overall_score=round(overall, 3),
        efficiency_delta=round(efficiency_delta, 3),
        confidence=round(confidence, 3),
        mutations_blocked=blocked,
        explanation=(
            f"Meta-optimization report {report_id}: "
            f"overall score {overall:.0%}, {len(weak)} weak system(s), {len(strong)} strong system(s). "
            f"Efficiency delta vs prior cycle: {efficiency_delta:+.0%}. "
            f"{blocked} mutation(s) blocked by confidence gate ({_MIN_CONFIDENCE_GATE:.0%})."
        ),
    )
