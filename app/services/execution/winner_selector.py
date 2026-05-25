"""
Winner Selection Engine.

Scores each variant using a weighted composite metric, selects a winner,
and computes a confidence score that controls downstream promotion.

All functions are pure — no DB access.

Scoring weights:
  viral_score       → 40 pts
  completion_rate   → 30 pts
  engagement_rate   → 20 pts
  views (relative)  → 10 pts
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_BENCH: Dict[str, Dict[str, float]] = {
    "youtube": {"eng_lo": 1.0, "eng_hi": 4.0, "comp_lo": 30.0, "comp_hi": 55.0},
    "tiktok":  {"eng_lo": 3.0, "eng_hi": 10.0, "comp_lo": 40.0, "comp_hi": 75.0},
}
_DEFAULT_BENCH = {"eng_lo": 1.5, "eng_hi": 5.0, "comp_lo": 30.0, "comp_hi": 60.0}

# Minimum winner advantage (ratio) to treat the result as conclusive
_MIN_ADVANTAGE = 1.10   # winner must score ≥10% higher than runner-up
_HIGH_ADVANTAGE = 1.30  # ≥30% higher = high confidence


@dataclass
class VariantResult:
    variant_tag:     str
    hook_style:      str
    viral_score:     Optional[float]
    completion_rate: Optional[float]
    engagement_rate: Optional[float]
    views:           Optional[int]
    config:          Dict[str, Any] = field(default_factory=dict)


@dataclass
class WinnerSelection:
    winner_tag:       str
    winner_score:     float
    runner_up_tag:    Optional[str]
    runner_up_score:  Optional[float]
    loser_tags:       List[str]
    confidence:       float
    explanation:      str
    sufficient_data:  bool
    scored_variants:  List[Dict[str, Any]]


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _composite_score(
    variant: VariantResult,
    bench: Dict[str, float],
    max_views: int,
) -> float:
    """0–100 composite score from available metrics."""
    score = 0.0
    weight_used = 0.0

    if variant.viral_score is not None:
        score += (variant.viral_score / 100) * 40
        weight_used += 40

    if variant.completion_rate is not None:
        comp_norm = _clamp(
            (variant.completion_rate - bench["comp_lo"]) /
            max(bench["comp_hi"] - bench["comp_lo"], 1),
            0, 1,
        )
        score += comp_norm * 30
        weight_used += 30

    if variant.engagement_rate is not None:
        eng_norm = _clamp(
            (variant.engagement_rate - bench["eng_lo"]) /
            max(bench["eng_hi"] - bench["eng_lo"], 1),
            0, 1,
        )
        score += eng_norm * 20
        weight_used += 20

    if variant.views is not None and max_views > 0:
        views_norm = _clamp(variant.views / max_views, 0, 1)
        score += views_norm * 10
        weight_used += 10

    if weight_used == 0:
        return 0.0

    # Rescale to 0–100 if only partial metrics available
    return round(score * (100 / weight_used), 1)


def _confidence(
    winner_score: float,
    runner_up_score: Optional[float],
    metrics_count: int,
    sufficient_data: bool,
) -> float:
    if not sufficient_data:
        return 0.30

    base = 0.40
    base += 0.10 * min(3, metrics_count) / 3   # up to +0.10 for having 3 metrics

    if runner_up_score is not None and runner_up_score > 0:
        advantage = winner_score / runner_up_score
        if advantage >= _HIGH_ADVANTAGE:
            base += 0.25
        elif advantage >= _MIN_ADVANTAGE:
            base += 0.15

    return round(min(0.95, base), 2)


def select(results: List[VariantResult], platform: str) -> WinnerSelection:
    if not results:
        return WinnerSelection(
            winner_tag="control", winner_score=0.0,
            runner_up_tag=None, runner_up_score=None,
            loser_tags=[], confidence=0.0,
            explanation="No variant results provided.",
            sufficient_data=False, scored_variants=[],
        )

    bench    = _BENCH.get(platform.lower(), _DEFAULT_BENCH)
    max_views = max((v.views or 0) for v in results)

    scored = []
    for v in results:
        cs = _composite_score(v, bench, max_views)
        scored.append({
            "variant_tag":     v.variant_tag,
            "hook_style":      v.hook_style,
            "viral_score":     v.viral_score,
            "completion_rate": v.completion_rate,
            "engagement_rate": v.engagement_rate,
            "views":           v.views,
            "composite_score": cs,
            "config":          v.config,
        })

    scored.sort(key=lambda x: x["composite_score"], reverse=True)
    winner     = scored[0]
    runner_up  = scored[1] if len(scored) > 1 else None
    losers     = [s["variant_tag"] for s in scored[2:]]

    # Data sufficiency: at least 2 variants must have ≥1 real metric
    has_data = sum(
        1 for s in scored
        if s["viral_score"] is not None or s["completion_rate"] is not None
    )
    sufficient = has_data >= 2

    # Count distinct metrics available in winning variant
    metrics_available = sum([
        winner["viral_score"] is not None,
        winner["completion_rate"] is not None,
        winner["engagement_rate"] is not None,
    ])

    conf = _confidence(
        winner_score=winner["composite_score"],
        runner_up_score=runner_up["composite_score"] if runner_up else None,
        metrics_count=metrics_available,
        sufficient_data=sufficient,
    )

    advantage_txt = ""
    if runner_up and runner_up["composite_score"] > 0:
        pct = ((winner["composite_score"] - runner_up["composite_score"]) /
               runner_up["composite_score"]) * 100
        advantage_txt = f" ({pct:.0f}% better than runner-up '{runner_up['variant_tag']}')"

    explanation = (
        f"'{winner['variant_tag']}' ({winner['hook_style']} hook) "
        f"scored {winner['composite_score']:.1f}/100{advantage_txt}."
    )

    logger.info(
        "[WinnerSelector] platform=%s winner=%s score=%.1f confidence=%.2f",
        platform, winner["variant_tag"], winner["composite_score"], conf,
    )

    return WinnerSelection(
        winner_tag=winner["variant_tag"],
        winner_score=winner["composite_score"],
        runner_up_tag=runner_up["variant_tag"] if runner_up else None,
        runner_up_score=runner_up["composite_score"] if runner_up else None,
        loser_tags=losers,
        confidence=conf,
        explanation=explanation,
        sufficient_data=sufficient,
        scored_variants=scored,
    )
