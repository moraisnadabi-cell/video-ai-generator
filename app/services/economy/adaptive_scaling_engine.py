"""
Adaptive Scaling Engine — Phase 16.
Auto-scale cognitive compute resources based on demand signals.
Implements scale-out / scale-in decisions with cooldown gates,
hysteresis, and tier-aware capacity planning.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_SCALE_OUT_THRESHOLD = 0.80   # utilization above this triggers scale-out
_SCALE_IN_THRESHOLD  = 0.30   # utilization below this triggers scale-in
_COOLDOWN_SECONDS    = 120.0  # min seconds between scaling events per type
_MAX_SCALE_FACTOR    = 3.0    # max 3× current capacity per event
_MIN_CAPACITY        = 1.0


@dataclass
class ScalingDecision:
    decision_id:    str
    resource_type:  str
    action:         str         # scale_out / scale_in / hold
    current_util:   float
    current_cap:    float
    target_cap:     float
    delta:          float
    trigger_reason: str
    cooldown_ok:    bool
    applied:        bool
    explanation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision_id":   self.decision_id,
            "resource_type": self.resource_type,
            "action":        self.action,
            "current_util":  round(self.current_util, 3),
            "current_cap":   round(self.current_cap, 3),
            "target_cap":    round(self.target_cap, 3),
            "delta":         round(self.delta, 3),
            "trigger_reason": self.trigger_reason,
            "cooldown_ok":   self.cooldown_ok,
            "applied":       self.applied,
            "explanation":   self.explanation,
        }


@dataclass
class ScalingPlan:
    plan_id:    str
    decisions:  List[ScalingDecision]
    scaled_out: List[str]
    scaled_in:  List[str]
    held:       List[str]
    net_delta:  float
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id":    self.plan_id,
            "decisions":  [d.to_dict() for d in self.decisions],
            "scaled_out": self.scaled_out,
            "scaled_in":  self.scaled_in,
            "held":       self.held,
            "net_delta":  round(self.net_delta, 3),
            "explanation": self.explanation,
        }


# Cooldown tracker (module-level, survives across calls)
_last_scaling: Dict[str, float] = {}


def plan(
    utilization_by_type: Dict[str, float],    # resource_type → current utilization 0-1
    capacity_by_type:    Dict[str, float],    # resource_type → current capacity
    context:             Optional[Dict[str, Any]] = None,
) -> ScalingPlan:
    decisions: List[ScalingDecision] = []
    scaled_out: List[str] = []
    scaled_in:  List[str] = []
    held:       List[str] = []
    net_delta = 0.0
    now = time.time()

    for rtype, util in utilization_by_type.items():
        cap     = capacity_by_type.get(rtype, 0.0)
        last    = _last_scaling.get(rtype, 0.0)
        cd_ok   = (now - last) >= _COOLDOWN_SECONDS

        if util >= _SCALE_OUT_THRESHOLD:
            action  = "scale_out"
            # Scale to handle 150% of current demand with 20% headroom
            target  = min(cap * _MAX_SCALE_FACTOR, cap * (util / 0.65))
            delta   = target - cap
            trigger = f"Utilization {util:.1%} ≥ threshold {_SCALE_OUT_THRESHOLD:.0%}"
        elif util <= _SCALE_IN_THRESHOLD and cap > _MIN_CAPACITY:
            action  = "scale_in"
            target  = max(_MIN_CAPACITY, cap * 0.60)
            delta   = target - cap
            trigger = f"Utilization {util:.1%} ≤ threshold {_SCALE_IN_THRESHOLD:.0%}"
        else:
            action  = "hold"
            target  = cap
            delta   = 0.0
            trigger = f"Utilization {util:.1%} within normal band."

        applied = (action != "hold") and cd_ok
        if applied:
            _last_scaling[rtype] = now

        if action == "scale_out":
            scaled_out.append(rtype)
        elif action == "scale_in":
            scaled_in.append(rtype)
        else:
            held.append(rtype)

        net_delta += delta if applied else 0.0

        explanation = (
            f"{rtype}: {action.upper()} cap {cap:.1f}→{target:.1f} "
            f"({'applied' if applied else 'blocked by cooldown'})."
        )
        decisions.append(ScalingDecision(
            decision_id=f"scale_{uuid.uuid4().hex[:8]}",
            resource_type=rtype,
            action=action,
            current_util=util,
            current_cap=cap,
            target_cap=target,
            delta=delta,
            trigger_reason=trigger,
            cooldown_ok=cd_ok,
            applied=applied,
            explanation=explanation,
        ))

    notes = []
    if scaled_out:
        notes.append(f"Scaled out: {', '.join(scaled_out)}.")
    if scaled_in:
        notes.append(f"Scaled in: {', '.join(scaled_in)}.")
    if held:
        notes.append(f"Held: {len(held)} type(s) within normal band.")

    return ScalingPlan(
        plan_id=f"sp_{uuid.uuid4().hex[:10]}",
        decisions=decisions,
        scaled_out=scaled_out,
        scaled_in=scaled_in,
        held=held,
        net_delta=net_delta,
        explanation=" ".join(notes) or "No scaling actions required.",
    )
