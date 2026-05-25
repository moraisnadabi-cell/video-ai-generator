"""
Strategic Value Evaluator — Phase 16.
Scores compute requests by their strategic value to the platform.
Factors: urgency, impact magnitude, agent priority tier, estimated ROI,
alignment with active goals, and time-sensitivity decay.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_AGENT_TIER_WEIGHTS: Dict[str, float] = {
    "critical":   1.00,
    "high":       0.80,
    "medium":     0.60,
    "low":        0.40,
    "background": 0.20,
}
_RESOURCE_STRATEGIC_WEIGHT: Dict[str, float] = {
    "inference": 1.00,
    "attention": 0.90,
    "gpu":       0.85,
    "cpu":       0.60,
    "memory":    0.55,
    "bandwidth": 0.40,
    "storage":   0.25,
}


@dataclass
class StrategicValueScore:
    score_id:       str
    agent_id:       str
    resource_type:  str
    quantity:       float
    score:          float          # 0.0 – 1.0
    urgency:        float
    impact:         float
    roi_estimate:   float
    tier_weight:    float
    time_decay:     float
    composite:      float
    priority_rank:  str            # critical / high / medium / low
    explanation:    str
    ts:             float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score_id":      self.score_id,
            "agent_id":      self.agent_id,
            "resource_type": self.resource_type,
            "quantity":      round(self.quantity, 3),
            "score":         round(self.score, 4),
            "urgency":       round(self.urgency, 3),
            "impact":        round(self.impact, 3),
            "roi_estimate":  round(self.roi_estimate, 3),
            "tier_weight":   round(self.tier_weight, 3),
            "time_decay":    round(self.time_decay, 3),
            "composite":     round(self.composite, 4),
            "priority_rank": self.priority_rank,
            "explanation":   self.explanation,
        }


def evaluate(
    agent_id:      str,
    resource_type: str,
    quantity:      float,
    agent_tier:    str = "medium",
    urgency:       float = 0.5,
    impact:        float = 0.5,
    roi_estimate:  float = 0.5,
    request_age_s: float = 0.0,
    context:       Optional[Dict[str, Any]] = None,
) -> StrategicValueScore:
    tier_w    = _AGENT_TIER_WEIGHTS.get(agent_tier, 0.60)
    res_w     = _RESOURCE_STRATEGIC_WEIGHT.get(resource_type, 0.50)

    # Time decay: requests older than 60s lose strategic urgency
    decay = max(0.10, 1.0 - (request_age_s / 120.0) * 0.5)

    # Quantity penalty: very large requests get slight discount to prevent monopoly
    qty_factor = 1.0 if quantity <= 10 else max(0.6, 1.0 - (quantity - 10) / 200.0)

    # Weighted composite
    composite = (
        urgency    * 0.30 +
        impact     * 0.25 +
        roi_estimate * 0.20 +
        tier_w     * 0.15 +
        res_w      * 0.10
    ) * decay * qty_factor

    score = round(min(1.0, composite), 4)

    if score >= 0.80:
        rank = "critical"
    elif score >= 0.60:
        rank = "high"
    elif score >= 0.40:
        rank = "medium"
    else:
        rank = "low"

    explanation = (
        f"Agent '{agent_id}' ({agent_tier} tier) requests {quantity:.1f}x {resource_type}. "
        f"Urgency={urgency:.2f} Impact={impact:.2f} ROI={roi_estimate:.2f} "
        f"DecayFactor={decay:.2f} → composite={composite:.3f} rank={rank}."
    )

    return StrategicValueScore(
        score_id=f"sv_{uuid.uuid4().hex[:10]}",
        agent_id=agent_id,
        resource_type=resource_type,
        quantity=quantity,
        score=score,
        urgency=urgency,
        impact=impact,
        roi_estimate=roi_estimate,
        tier_weight=tier_w,
        time_decay=decay,
        composite=composite,
        priority_rank=rank,
        explanation=explanation,
    )


def rank_requests(requests: List[Dict[str, Any]]) -> List[StrategicValueScore]:
    scores = []
    for r in requests:
        s = evaluate(
            agent_id=r.get("agent_id", "unknown"),
            resource_type=r.get("resource_type", "cpu"),
            quantity=r.get("quantity", 1.0),
            agent_tier=r.get("agent_tier", "medium"),
            urgency=r.get("urgency", 0.5),
            impact=r.get("impact", 0.5),
            roi_estimate=r.get("roi_estimate", 0.5),
            request_age_s=r.get("age_s", 0.0),
        )
        scores.append(s)
    return sorted(scores, key=lambda s: -s.score)
