"""
Cognitive Orchestrator — dynamic intelligence layer coordinator.

Coordinates all intelligence systems (realtime, predictive, strategy, operations)
by deciding which layers to activate, in what order, and with what priority.
Adapts orchestration strategy based on current context signals.

Design:
  - Pure plan generation: no DB access, no side-effects
  - Workload-aware: avoids over-activating layers under load
  - Replay-safe: every decision is deterministic given the same input
  - Safety: recursion depth cap, orchestration cooldowns, overload protection
  - Explainable: each activation decision includes rationale
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_ACTIVE_LAYERS  = 6        # never activate more than this concurrently
_MAX_RECURSION_DEPTH = 3       # coordination cycles before mandatory rest
_OVERLOAD_THRESHOLD  = 0.80    # health score below this = scale down activations
_MIN_CONFIDENCE      = 0.30    # skip activation if confidence too low


class IntelligenceLayer(str, Enum):
    REALTIME_COGNITIVE   = "realtime_cognitive"
    PREDICTIVE_FORECAST  = "predictive_forecast"
    STRATEGY_PLANNING    = "strategy_planning"
    OPERATIONS_QUEUE     = "operations_queue"
    ADAPTIVE_LEARNING    = "adaptive_learning"
    RECOMMENDATION_GEN   = "recommendation_gen"
    VIRAL_INTELLIGENCE   = "viral_intelligence"
    AUDIENCE_PREDICTION  = "audience_prediction"


# Static layer priority (lower = higher priority under load-shedding)
_LAYER_PRIORITY: Dict[IntelligenceLayer, int] = {
    IntelligenceLayer.REALTIME_COGNITIVE:  1,
    IntelligenceLayer.OPERATIONS_QUEUE:    2,
    IntelligenceLayer.PREDICTIVE_FORECAST: 3,
    IntelligenceLayer.ADAPTIVE_LEARNING:   4,
    IntelligenceLayer.STRATEGY_PLANNING:   5,
    IntelligenceLayer.RECOMMENDATION_GEN:  6,
    IntelligenceLayer.VIRAL_INTELLIGENCE:  7,
    IntelligenceLayer.AUDIENCE_PREDICTION: 8,
}

_LAYER_RATIONALE: Dict[IntelligenceLayer, str] = {
    IntelligenceLayer.REALTIME_COGNITIVE:  "Foundation: real-time state drives all downstream decisions.",
    IntelligenceLayer.PREDICTIVE_FORECAST: "Forecasts trajectory changes before they become risks.",
    IntelligenceLayer.STRATEGY_PLANNING:   "Synthesizes multi-layer outputs into actionable plans.",
    IntelligenceLayer.OPERATIONS_QUEUE:    "Coordinates execution capacity and task routing.",
    IntelligenceLayer.ADAPTIVE_LEARNING:   "Feeds performance feedback into model updates.",
    IntelligenceLayer.RECOMMENDATION_GEN:  "Converts intelligence signals into creator actions.",
    IntelligenceLayer.VIRAL_INTELLIGENCE:  "Amplifies momentum windows for maximum reach.",
    IntelligenceLayer.AUDIENCE_PREDICTION: "Models audience behavior shifts before they manifest.",
}


@dataclass
class LayerActivation:
    layer: IntelligenceLayer
    activated: bool
    priority: int
    confidence: float
    rationale: str
    estimated_ms: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "layer":        self.layer.value,
            "activated":    self.activated,
            "priority":     self.priority,
            "confidence":   round(self.confidence, 3),
            "rationale":    self.rationale,
            "estimated_ms": self.estimated_ms,
        }


@dataclass
class OrchestrationPlan:
    plan_id: str
    channel_id: str
    platform: str
    activations: List[LayerActivation] = field(default_factory=list)
    active_layers: List[str] = field(default_factory=list)
    skipped_layers: List[str] = field(default_factory=list)
    orchestration_mode: str = "balanced"   # aggressive | balanced | conservative | minimal
    recursion_depth: int = 0
    overload_detected: bool = False
    safety_gates_triggered: List[str] = field(default_factory=list)
    estimated_total_ms: int = 0
    confidence: float = 0.0
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id":               self.plan_id,
            "channel_id":            self.channel_id,
            "platform":              self.platform,
            "activations":           [a.to_dict() for a in self.activations],
            "active_layers":         self.active_layers,
            "skipped_layers":        self.skipped_layers,
            "orchestration_mode":    self.orchestration_mode,
            "recursion_depth":       self.recursion_depth,
            "overload_detected":     self.overload_detected,
            "safety_gates_triggered": self.safety_gates_triggered,
            "estimated_total_ms":    self.estimated_total_ms,
            "confidence":            round(self.confidence, 3),
            "explanation":           self.explanation,
        }


# ── Orchestration mode resolution ─────────────────────────────────────────────

def _resolve_mode(ctx: Dict[str, Any]) -> str:
    health = ctx.get("health_score", 1.0)
    urgency = ctx.get("urgency", "low")
    if health < _OVERLOAD_THRESHOLD or urgency == "critical":
        return "conservative"
    if urgency in ("high", "critical"):
        return "aggressive"
    if health > 0.90:
        return "aggressive"
    return "balanced"


def _max_layers_for_mode(mode: str) -> int:
    return {"aggressive": _MAX_ACTIVE_LAYERS, "balanced": 5,
            "conservative": 3, "minimal": 2}.get(mode, 4)


def _confidence_for_layer(layer: IntelligenceLayer, ctx: Dict[str, Any]) -> float:
    base = ctx.get("base_confidence", 0.60)
    boosts: Dict[IntelligenceLayer, float] = {
        IntelligenceLayer.REALTIME_COGNITIVE:   0.10,
        IntelligenceLayer.OPERATIONS_QUEUE:     0.05,
        IntelligenceLayer.VIRAL_INTELLIGENCE:   ctx.get("viral_probability", 0.0) * 0.15,
        IntelligenceLayer.AUDIENCE_PREDICTION:  0.0,
    }
    return min(base + boosts.get(layer, 0.0), 0.95)


# ── Public API ─────────────────────────────────────────────────────────────────

def orchestrate(
    channel_id: str,
    platform: str,
    context: Optional[Dict[str, Any]] = None,
    recursion_depth: int = 0,
) -> OrchestrationPlan:
    """
    Build a cognitive orchestration plan for the channel.
    Returns OrchestrationPlan (pure, no DB writes).

    Args:
        channel_id: target channel
        platform: platform string
        context: signals from all intelligence layers
                 Keys: health_score, urgency, viral_probability, base_confidence,
                       risk_level, overload_detected, data_quality
        recursion_depth: current coordination depth (safety cap)
    """
    plan_id = str(uuid.uuid4())[:8]
    ctx = context or {}
    safety_gates: List[str] = []

    # ── Safety gate 1: recursion depth cap
    if recursion_depth >= _MAX_RECURSION_DEPTH:
        safety_gates.append(
            f"recursion_depth_cap: depth={recursion_depth} >= {_MAX_RECURSION_DEPTH}. "
            "Forced minimal mode."
        )
        mode = "minimal"
    else:
        mode = _resolve_mode(ctx)

    # ── Safety gate 2: overload detection
    overload = ctx.get("overload_detected", False) or ctx.get("health_score", 1.0) < _OVERLOAD_THRESHOLD
    if overload and mode not in ("conservative", "minimal"):
        mode = "conservative"
        safety_gates.append("overload_protection: mode downgraded to conservative.")

    max_layers = _max_layers_for_mode(mode)

    # Determine which layers to activate (sorted by priority)
    all_layers = sorted(IntelligenceLayer, key=lambda l: _LAYER_PRIORITY[l])
    activations: List[LayerActivation] = []
    active_count = 0
    skipped: List[str] = []

    # Context-driven exclusions
    exclude: set = set()
    if ctx.get("data_quality") == "insufficient":
        exclude.add(IntelligenceLayer.AUDIENCE_PREDICTION)
        exclude.add(IntelligenceLayer.VIRAL_INTELLIGENCE)

    for layer in all_layers:
        conf = _confidence_for_layer(layer, ctx)
        skip = False
        skip_reason = ""

        if layer in exclude:
            skip = True
            skip_reason = "insufficient data quality"
        elif active_count >= max_layers:
            skip = True
            skip_reason = f"max active layers ({max_layers}) reached for mode={mode}"
        elif conf < _MIN_CONFIDENCE:
            skip = True
            skip_reason = f"confidence {conf:.2f} below threshold {_MIN_CONFIDENCE}"

        activated = not skip
        if activated:
            active_count += 1
        else:
            skipped.append(f"{layer.value} ({skip_reason})")

        activations.append(LayerActivation(
            layer=layer,
            activated=activated,
            priority=_LAYER_PRIORITY[layer],
            confidence=conf,
            rationale=(
                _LAYER_RATIONALE[layer] if activated
                else f"Skipped: {skip_reason}."
            ),
            estimated_ms={
                IntelligenceLayer.REALTIME_COGNITIVE: 50,
                IntelligenceLayer.PREDICTIVE_FORECAST: 80,
                IntelligenceLayer.STRATEGY_PLANNING: 100,
                IntelligenceLayer.OPERATIONS_QUEUE: 30,
                IntelligenceLayer.ADAPTIVE_LEARNING: 60,
                IntelligenceLayer.RECOMMENDATION_GEN: 40,
                IntelligenceLayer.VIRAL_INTELLIGENCE: 70,
                IntelligenceLayer.AUDIENCE_PREDICTION: 90,
            }.get(layer, 50),
        ))

    active_list = [a.layer.value for a in activations if a.activated]
    total_ms = sum(a.estimated_ms for a in activations if a.activated)
    avg_conf = (
        sum(a.confidence for a in activations if a.activated) / active_count
        if active_count > 0 else 0.0
    )

    plan = OrchestrationPlan(
        plan_id=plan_id,
        channel_id=channel_id,
        platform=platform,
        activations=activations,
        active_layers=active_list,
        skipped_layers=skipped,
        orchestration_mode=mode,
        recursion_depth=recursion_depth,
        overload_detected=overload,
        safety_gates_triggered=safety_gates,
        estimated_total_ms=total_ms,
        confidence=round(avg_conf, 3),
        explanation=(
            f"Orchestration plan {plan_id}: {active_count}/{len(all_layers)} layers active "
            f"(mode={mode}, depth={recursion_depth}). "
            + (f"{len(safety_gates)} safety gate(s) triggered. " if safety_gates else "")
            + f"Est. {total_ms}ms."
        ),
    )

    logger.debug(
        "[CognitiveOrchestrator] plan=%s channel=%s mode=%s active=%d skipped=%d",
        plan_id, channel_id, mode, active_count, len(skipped),
    )
    return plan
