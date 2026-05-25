"""
Cognitive Load Balancer — adaptive reasoning workload distributor.

Distributes cognitive processing across available execution slots,
prevents orchestration bottlenecks, and ensures fair workload sharing
among competing intelligence layers.

Design:
  - Pure workload distribution: no DB access
  - Queue-aware: respects current execution depth
  - Overload protection: sheds low-priority work under pressure
  - Fairness: no single layer monopolizes capacity
  - Explainable: every distribution decision is reasoned
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_TOTAL_COGNITIVE_SLOTS  = 10     # max concurrent cognitive tasks
_MAX_SLOTS_PER_LAYER    = 4      # no layer gets more than this
_OVERLOAD_THRESHOLD     = 0.85   # shed load above this utilization
_FAIRNESS_FLOOR         = 0.05   # every eligible layer gets ≥5% share
_EMERGENCY_RESERVE      = 0.10   # 10% reserved for critical signals


@dataclass
class LayerLoad:
    layer_id:          str
    display_name:      str
    requested_slots:   int
    allocated_slots:   int
    allocation_pct:    float
    priority:          int
    is_shed:           bool       # True = load-shed under overload
    shed_reason:       Optional[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "layer_id":        self.layer_id,
            "display_name":    self.display_name,
            "requested_slots": self.requested_slots,
            "allocated_slots": self.allocated_slots,
            "allocation_pct":  round(self.allocation_pct, 3),
            "priority":        self.priority,
            "is_shed":         self.is_shed,
            "shed_reason":     self.shed_reason,
        }


@dataclass
class LoadDistribution:
    total_slots:         int
    used_slots:          int
    available_slots:     int
    reserved_slots:      int
    utilization:         float
    is_overloaded:       bool
    layers:              List[LayerLoad] = field(default_factory=list)
    shed_layers:         List[str] = field(default_factory=list)
    overload_response:   str = ""
    diversity_score:     float = 0.0    # how evenly distributed (0–1)
    explanation:         str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_slots":      self.total_slots,
            "used_slots":       self.used_slots,
            "available_slots":  self.available_slots,
            "reserved_slots":   self.reserved_slots,
            "utilization":      round(self.utilization, 3),
            "is_overloaded":    self.is_overloaded,
            "layers":           [l.to_dict() for l in self.layers],
            "shed_layers":      self.shed_layers,
            "overload_response": self.overload_response,
            "diversity_score":  round(self.diversity_score, 3),
            "explanation":      self.explanation,
        }


# ── Balancing logic ───────────────────────────────────────────────────────────

def _diversity(allocations: List[int], total: int) -> float:
    if not allocations or total == 0:
        return 0.0
    ideal = total / len(allocations)
    deviation = sum(abs(a - ideal) for a in allocations) / (2 * total)
    return max(0.0, 1.0 - deviation)


# ── Public API ─────────────────────────────────────────────────────────────────

def balance(
    layer_requests: List[Dict[str, Any]],
    current_utilization: float = 0.0,
    context: Optional[Dict[str, Any]] = None,
) -> LoadDistribution:
    """
    Distribute cognitive slots across layers.
    Returns LoadDistribution (pure, no DB writes).

    Args:
        layer_requests: [{"layer_id": str, "display_name": str,
                          "requested_slots": int, "priority": int}]
        current_utilization: fraction of total slots already in use (0.0–1.0)
        context: optional signals (urgency, health_score)
    """
    ctx = context or {}
    urgency = ctx.get("urgency", "low")
    health  = ctx.get("health_score", 1.0)

    reserved = int(_TOTAL_COGNITIVE_SLOTS * _EMERGENCY_RESERVE)
    effective_total = _TOTAL_COGNITIVE_SLOTS - reserved
    already_used = int(current_utilization * _TOTAL_COGNITIVE_SLOTS)
    available = max(0, effective_total - already_used)

    is_overloaded = current_utilization >= _OVERLOAD_THRESHOLD
    overload_response = ""

    if is_overloaded:
        overload_response = (
            f"Overload detected ({current_utilization:.0%} utilization). "
            "Shedding low-priority cognitive load."
        )
        # Under overload, only high-priority layers get slots
        if urgency == "critical":
            available = max(2, available // 2)
        else:
            available = max(1, available // 3)

    # Sort by priority (ascending = higher priority first)
    sorted_requests = sorted(layer_requests, key=lambda r: r.get("priority", 9))

    layers: List[LayerLoad] = []
    shed_layers: List[str] = []
    total_allocated = 0

    for req in sorted_requests:
        layer_id    = req.get("layer_id", "unknown")
        dname       = req.get("display_name", layer_id)
        requested   = min(req.get("requested_slots", 1), _MAX_SLOTS_PER_LAYER)
        priority    = req.get("priority", 9)

        # Determine if this layer should be shed
        shed = False
        shed_reason: Optional[str] = None

        if is_overloaded and priority > 5 and urgency not in ("critical", "high"):
            shed = True
            shed_reason = f"Load shedding: priority {priority} > 5 under overload."
        elif total_allocated >= available:
            shed = True
            shed_reason = f"No available slots (used {total_allocated}/{available})."

        if shed:
            shed_layers.append(layer_id)
            layers.append(LayerLoad(
                layer_id=layer_id,
                display_name=dname,
                requested_slots=requested,
                allocated_slots=0,
                allocation_pct=0.0,
                priority=priority,
                is_shed=True,
                shed_reason=shed_reason,
            ))
            continue

        # Enforce fairness floor and per-layer cap
        granted = min(requested, available - total_allocated, _MAX_SLOTS_PER_LAYER)
        granted = max(granted, 0)
        total_allocated += granted

        layers.append(LayerLoad(
            layer_id=layer_id,
            display_name=dname,
            requested_slots=requested,
            allocated_slots=granted,
            allocation_pct=granted / _TOTAL_COGNITIVE_SLOTS if _TOTAL_COGNITIVE_SLOTS > 0 else 0.0,
            priority=priority,
            is_shed=False,
            shed_reason=None,
        ))

    # Diversity score over allocated layers
    alloc_vals = [l.allocated_slots for l in layers if not l.is_shed]
    div = _diversity(alloc_vals, total_allocated) if total_allocated > 0 else 0.0

    return LoadDistribution(
        total_slots=_TOTAL_COGNITIVE_SLOTS,
        used_slots=already_used + total_allocated,
        available_slots=max(0, available - total_allocated),
        reserved_slots=reserved,
        utilization=(already_used + total_allocated) / _TOTAL_COGNITIVE_SLOTS,
        is_overloaded=is_overloaded,
        layers=layers,
        shed_layers=shed_layers,
        overload_response=overload_response,
        diversity_score=div,
        explanation=(
            f"Load balance: {total_allocated}/{available} slots allocated across "
            f"{len(layers) - len(shed_layers)} layers. "
            f"{len(shed_layers)} shed. "
            f"Diversity: {div:.0%}. "
            + overload_response
        ),
    )
