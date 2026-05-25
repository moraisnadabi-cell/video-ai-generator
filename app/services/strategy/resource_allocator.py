"""
Resource Allocator — pure strategic capacity allocation engine.

Allocates experimentation budget, content focus areas, and
optimization resources across competing strategic priorities.

Design:
  - Pure function: no DB access
  - Diversity preservation: no single area gets >50% of capacity
  - Explainable allocation with rationale
  - Anti-overoptimization: reserves 20% for stability
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# Hard cap per single area (anti-overoptimization)
_MAX_ALLOCATION = 0.50
_STABILITY_RESERVE = 0.20    # always reserved for non-experimental content


@dataclass
class ResourceBucket:
    area: str
    label: str
    allocation_pct: float        # 0–100
    priority: str
    rationale: str
    actions: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "area":           self.area,
            "label":          self.label,
            "allocation_pct": round(self.allocation_pct, 1),
            "priority":       self.priority,
            "rationale":      self.rationale,
            "actions":        self.actions,
        }


@dataclass
class ResourceAllocation:
    channel_id: str
    platform: str
    horizon_days: int
    buckets: List[ResourceBucket] = field(default_factory=list)
    total_allocated_pct: float = 0.0
    stability_reserve_pct: float = _STABILITY_RESERVE * 100
    diversity_score: float = 0.0   # 0–1: 1 = perfectly balanced
    confidence: float = 0.0
    data_quality: str = "insufficient"
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":           self.channel_id,
            "platform":             self.platform,
            "horizon_days":         self.horizon_days,
            "buckets":              [b.to_dict() for b in self.buckets],
            "total_allocated_pct":  round(self.total_allocated_pct, 1),
            "stability_reserve_pct": round(self.stability_reserve_pct, 1),
            "diversity_score":      round(self.diversity_score, 3),
            "confidence":           round(self.confidence, 3),
            "data_quality":         self.data_quality,
            "explanation":          self.explanation,
        }


# ── Allocation logic ──────────────────────────────────────────────────────────

def _normalize(weights: Dict[str, float]) -> Dict[str, float]:
    """Normalize weights to sum to 1.0, then cap each at _MAX_ALLOCATION."""
    total = sum(weights.values())
    if total == 0:
        return {k: 1 / len(weights) for k in weights}
    normalized = {k: v / total for k, v in weights.items()}
    # Apply cap and redistribute excess
    capped: Dict[str, float] = {}
    excess = 0.0
    uncapped_keys = []
    for k, v in normalized.items():
        if v > _MAX_ALLOCATION:
            capped[k] = _MAX_ALLOCATION
            excess += v - _MAX_ALLOCATION
        else:
            capped[k] = v
            uncapped_keys.append(k)
    if excess > 0 and uncapped_keys:
        per_key = excess / len(uncapped_keys)
        for k in uncapped_keys:
            capped[k] = min(_MAX_ALLOCATION, capped[k] + per_key)
    return capped


# ── Public API ────────────────────────────────────────────────────────────────

def allocate(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    horizon_days: int = 30,
    context: Dict[str, Any] | None = None,
) -> ResourceAllocation:
    """
    Allocate optimization capacity across strategic areas.
    Returns ResourceAllocation (pure, no DB writes).
    """
    n = len(video_performances)
    quality = "insufficient" if n < 5 else ("low" if n < 10 else ("medium" if n < 20 else "high"))
    base_conf = {"insufficient": 0.30, "low": 0.45, "medium": 0.62, "high": 0.75}.get(quality, 0.40)
    ctx = context or {}

    risk       = ctx.get("risk_level", "low")
    saturation = ctx.get("saturation_level", "none")
    velocity   = ctx.get("growth_velocity", "steady")
    fatigue    = ctx.get("fatigue_level", "low")

    # Raw weights before normalization
    weights: Dict[str, float] = {
        "hook_experimentation":   0.20,
        "retention_optimization": 0.20,
        "engagement_testing":     0.15,
        "trend_capture":          0.10,
        "audience_diversification": 0.10,
        "content_quality":        0.10,
        # 0.15 goes to stability reserve (handled separately)
    }

    # Adjust for context
    if risk in ("high", "critical") or fatigue in ("high", "critical"):
        weights["retention_optimization"] += 0.15
        weights["trend_capture"]          -= 0.05
        weights["audience_diversification"] -= 0.05

    if saturation in ("high", "critical"):
        weights["hook_experimentation"] += 0.10
        weights["engagement_testing"]   += 0.05
        weights["content_quality"]      -= 0.05
        weights["audience_diversification"] -= 0.05

    if velocity == "accelerating":
        weights["trend_capture"]    += 0.10
        weights["content_quality"]  += 0.05
        weights["retention_optimization"] -= 0.05

    if velocity in ("stalled", "decelerating"):
        weights["retention_optimization"] += 0.10
        weights["hook_experimentation"]   += 0.05
        weights["trend_capture"]          -= 0.05

    # Clamp negatives
    weights = {k: max(0.0, v) for k, v in weights.items()}

    # Normalize over the 80% available (20% always goes to stability)
    available = 1.0 - _STABILITY_RESERVE
    normalized = _normalize(weights)
    scaled     = {k: v * available * 100 for k, v in normalized.items()}

    area_meta: Dict[str, Dict[str, Any]] = {
        "hook_experimentation": {
            "label":    "Hook Experimentation",
            "priority": "high" if saturation in ("high", "critical") else "medium",
            "rationale": "Test new hook styles to maintain audience novelty.",
            "actions":  ["Rotate hook style every 3 uploads.", "Document performance per hook type."],
        },
        "retention_optimization": {
            "label":    "Retention Optimization",
            "priority": "critical" if risk in ("high", "critical") else "high",
            "rationale": "Completion rate is the highest-leverage metric for algorithmic reach.",
            "actions":  ["Shorten under-performing content.", "Move value earlier in video."],
        },
        "engagement_testing": {
            "label":    "Engagement Testing",
            "priority": "medium",
            "rationale": "CTA and interactive element tests to grow comments and saves.",
            "actions":  ["Test CTA variations.", "Add community question at end of video."],
        },
        "trend_capture": {
            "label":    "Trend Capture",
            "priority": "high" if velocity == "accelerating" else "low",
            "rationale": "Align content with active momentum signals for organic discovery.",
            "actions":  ["Monitor trend forecast weekly.", "Plan 2 trend-aligned videos/cycle."],
        },
        "audience_diversification": {
            "label":    "Audience Diversification",
            "priority": "low" if horizon_days < 30 else "medium",
            "rationale": "Reduce dependence on single demographic.",
            "actions":  ["Identify 1 adjacent audience segment.", "Produce 1 series/month for new segment."],
        },
        "content_quality": {
            "label":    "Content Quality Investment",
            "priority": "medium",
            "rationale": "Baseline production quality improvements compound over time.",
            "actions":  ["Review top-10 competitor videos for production quality gaps.", "Improve audio clarity."],
        },
    }

    buckets: List[ResourceBucket] = []
    for area, pct in scaled.items():
        meta = area_meta.get(area, {"label": area, "priority": "medium", "rationale": "", "actions": []})
        buckets.append(ResourceBucket(
            area=area,
            label=meta["label"],
            allocation_pct=round(pct, 1),
            priority=meta["priority"],
            rationale=meta["rationale"],
            actions=meta["actions"],
        ))

    # Add stability reserve bucket
    buckets.append(ResourceBucket(
        area="stability_reserve",
        label="Stability Reserve",
        allocation_pct=round(_STABILITY_RESERVE * 100, 1),
        priority="low",
        rationale="Reserved for proven, non-experimental content. Prevents over-optimization collapse.",
        actions=["1 in 5 uploads uses proven format with no changes.", "Use as performance control group."],
    ))

    buckets.sort(key=lambda b: {"critical": 4, "high": 3, "medium": 2, "low": 1}.get(b.priority, 1), reverse=True)

    total = sum(b.allocation_pct for b in buckets)
    # Diversity: how even is the distribution across non-stability buckets
    exp_buckets = [b for b in buckets if b.area != "stability_reserve"]
    ideal = 100.0 / len(exp_buckets) if exp_buckets else 1.0
    div = 1.0 - (sum(abs(b.allocation_pct - ideal) for b in exp_buckets) / (2 * 100)) if exp_buckets else 0.0

    ra = ResourceAllocation(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        buckets=buckets,
        total_allocated_pct=round(total, 1),
        stability_reserve_pct=round(_STABILITY_RESERVE * 100, 1),
        diversity_score=round(max(0.0, div), 3),
        confidence=round(base_conf, 3),
        data_quality=quality,
        explanation=(
            f"Resource allocation across {len(buckets)-1} areas "
            f"+ {_STABILITY_RESERVE*100:.0f}% stability reserve. "
            f"Diversity score: {div:.0%}."
        ),
    )

    logger.debug(
        "[ResourceAllocator] channel=%s buckets=%d diversity=%.2f",
        channel_id, len(buckets), div,
    )
    return ra
