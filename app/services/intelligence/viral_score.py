"""
Viral Score Engine.

Generates a 0-100 explainable viral score from analytics snapshot data.
Each factor is scored independently and combined with fixed weights.
Output includes breakdown, strongest/weakest factors, and confidence level.

Weights:
  retention_quality   30 pts  — completion_rate + retention curve stability
  engagement_rate     25 pts  — (likes+comments+shares)/views benchmarked
  watch_time_quality  20 pts  — avg_view_duration / video_duration efficiency
  ctr                 10 pts  — click-through rate benchmarked per platform
  view_velocity       10 pts  — views/hour growth rate
  audience_stability   5 pts  — low drop-rate throughout video
"""
from __future__ import annotations
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Platform benchmarks ───────────────────────────────────────────────────────
# Source: industry averages; used to normalize scores across platforms.

_BENCH: Dict[str, Dict[str, float]] = {
    "youtube": {
        "ctr_low": 2.0,   "ctr_high": 7.0,
        "eng_low": 1.0,   "eng_high": 4.0,
        "comp_low": 30.0, "comp_high": 55.0,
    },
    "tiktok": {
        "ctr_low": 0.5,   "ctr_high": 3.0,   # Research API; limited data
        "eng_low": 3.0,   "eng_high": 10.0,
        "comp_low": 40.0, "comp_high": 75.0,
    },
}

_DEFAULT_BENCH = _BENCH["youtube"]


def _bench(platform: str) -> Dict[str, float]:
    return _BENCH.get(platform.lower(), _DEFAULT_BENCH)


# ── Result types ──────────────────────────────────────────────────────────────

@dataclass
class FactorScore:
    name:      str
    score:     float   # 0–max_score
    max_score: float
    label:     str     # excellent | good | average | weak
    reason:    str
    weight:    float   # contribution to total (0–1)

    @property
    def pct(self) -> float:
        return round(self.score / self.max_score * 100, 1) if self.max_score else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name":      self.name,
            "score":     round(self.score, 2),
            "max_score": self.max_score,
            "pct":       self.pct,
            "label":     self.label,
            "reason":    self.reason,
        }


@dataclass
class ViralScoreResult:
    video_id:          str
    platform:          str
    viral_score:       float        # 0–100
    confidence:        float        # 0–1
    classification:    str          # viral | strong | average | weak
    factors:           List[FactorScore] = field(default_factory=list)
    strongest_factors: List[str]    = field(default_factory=list)
    weakest_factors:   List[str]    = field(default_factory=list)
    computed_at:       datetime     = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "video_id":          self.video_id,
            "platform":          self.platform,
            "viral_score":       round(self.viral_score, 2),
            "confidence":        round(self.confidence, 3),
            "classification":    self.classification,
            "factors":           [f.to_dict() for f in self.factors],
            "strongest_factors": self.strongest_factors,
            "weakest_factors":   self.weakest_factors,
            "computed_at":       self.computed_at.isoformat(),
        }


# ── Individual factor scorers ─────────────────────────────────────────────────

def _label(pct: float) -> str:
    if pct >= 80:  return "excellent"
    if pct >= 55:  return "good"
    if pct >= 30:  return "average"
    return "weak"


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def score_retention(
    completion_rate: float,
    avg_drop_rate: float,
    platform: str,
) -> FactorScore:
    """0–30 pts. Completion rate + curve stability."""
    b = _bench(platform)
    comp_norm = _clamp01(
        (completion_rate - b["comp_low"]) / max(b["comp_high"] - b["comp_low"], 1)
    )
    # Penalise high drop-rate (>3%/point is volatile)
    stability = _clamp01(1.0 - avg_drop_rate / 5.0)
    raw = (comp_norm * 0.7 + stability * 0.3) * 30
    pct = raw / 30 * 100
    return FactorScore(
        name="retention_quality",
        score=round(raw, 2),
        max_score=30,
        label=_label(pct),
        reason=(
            f"Completion {completion_rate:.1f}% "
            f"(benchmark {b['comp_low']}–{b['comp_high']}%), "
            f"drop_rate {avg_drop_rate:.2f}%/pt"
        ),
        weight=0.30,
    )


def score_engagement(engagement_rate: float, platform: str) -> FactorScore:
    """0–25 pts. Engagement rate benchmarked per platform."""
    b = _bench(platform)
    norm = _clamp01(
        (engagement_rate - b["eng_low"]) / max(b["eng_high"] - b["eng_low"], 1)
    )
    raw = norm * 25
    pct = raw / 25 * 100
    return FactorScore(
        name="engagement_rate",
        score=round(raw, 2),
        max_score=25,
        label=_label(pct),
        reason=(
            f"Engagement {engagement_rate:.2f}% "
            f"(benchmark {b['eng_low']}–{b['eng_high']}%)"
        ),
        weight=0.25,
    )


def score_watch_time(
    avg_view_duration: float,
    video_duration: float,
) -> FactorScore:
    """0–20 pts. Ratio of avg view duration to total video duration."""
    if not video_duration:
        ratio = 0.5
        reason = "Video duration unknown — neutral estimate"
    else:
        ratio = _clamp01(avg_view_duration / video_duration)
        reason = (
            f"Avg view {avg_view_duration:.0f}s / "
            f"duration {video_duration:.0f}s = {ratio*100:.1f}% watched"
        )
    raw = ratio * 20
    pct = raw / 20 * 100
    return FactorScore(
        name="watch_time_quality",
        score=round(raw, 2),
        max_score=20,
        label=_label(pct),
        reason=reason,
        weight=0.20,
    )


def score_ctr(ctr: float, platform: str) -> FactorScore:
    """0–10 pts. CTR benchmarked per platform."""
    b = _bench(platform)
    if ctr == 0:
        raw = 5.0  # neutral when data unavailable (TikTok Research API)
        reason = "CTR data unavailable — neutral score applied"
        label = "average"
    else:
        norm = _clamp01((ctr - b["ctr_low"]) / max(b["ctr_high"] - b["ctr_low"], 1))
        raw = norm * 10
        reason = f"CTR {ctr:.2f}% (benchmark {b['ctr_low']}–{b['ctr_high']}%)"
        label = _label(raw / 10 * 100)
    return FactorScore(
        name="ctr",
        score=round(raw, 2),
        max_score=10,
        label=label,
        reason=reason,
        weight=0.10,
    )


def score_view_velocity(views: int, velocity: float) -> FactorScore:
    """0–10 pts. Log-normalized view velocity (views/hour)."""
    if velocity <= 0 or views == 0:
        raw = 0.0
        reason = "No velocity data — insufficient snapshot history"
    else:
        # log scale: 1 view/hr → 0, 1000 view/hr → ~10
        raw = _clamp01(math.log10(max(velocity, 1)) / 3.0) * 10
        reason = f"View velocity {velocity:.1f} views/hour"
    pct = raw / 10 * 100
    return FactorScore(
        name="view_velocity",
        score=round(raw, 2),
        max_score=10,
        label=_label(pct),
        reason=reason,
        weight=0.10,
    )


def score_audience_stability(avg_drop_rate: float) -> FactorScore:
    """0–5 pts. Penalizes volatile retention curves."""
    # avg_drop_rate is % per point; <1% = stable, >4% = volatile
    stability = _clamp01(1.0 - avg_drop_rate / 4.0)
    raw = stability * 5
    pct = raw / 5 * 100
    return FactorScore(
        name="audience_stability",
        score=round(raw, 2),
        max_score=5,
        label=_label(pct),
        reason=f"Average retention drop per point: {avg_drop_rate:.2f}%",
        weight=0.05,
    )


# ── Main scorer ───────────────────────────────────────────────────────────────

def compute(
    video_id: str,
    platform: str,
    views: int,
    likes: int,
    comments: int,
    shares: int,
    completion_rate: float,
    average_view_duration: float,
    video_duration: float,
    ctr: float,
    engagement_rate: float,
    avg_drop_rate: float   = 0.0,
    view_velocity: float   = 0.0,
    snapshot_id: Optional[str] = None,
) -> ViralScoreResult:
    """
    Compute viral score from pre-calculated analytics fields.
    All inputs are plain Python values — no DB access.
    """

    factors = [
        score_retention(completion_rate, avg_drop_rate, platform),
        score_engagement(engagement_rate, platform),
        score_watch_time(average_view_duration, video_duration),
        score_ctr(ctr, platform),
        score_view_velocity(views, view_velocity),
        score_audience_stability(avg_drop_rate),
    ]

    total = sum(f.score for f in factors)
    total = round(min(total, 100.0), 2)

    # Confidence: penalize missing data signals
    data_signals = sum([
        1 if views > 0 else 0,
        1 if completion_rate > 0 else 0,
        1 if engagement_rate > 0 else 0,
        1 if ctr > 0 else 0,
        1 if view_velocity > 0 else 0,
        1 if avg_drop_rate > 0 else 0,
    ])
    confidence = round(data_signals / 6, 3)

    # Classification
    if total >= 75:   classification = "viral"
    elif total >= 55: classification = "strong"
    elif total >= 35: classification = "average"
    else:             classification = "weak"

    # Strongest/weakest by pct of max
    sorted_f = sorted(factors, key=lambda f: f.pct, reverse=True)
    strongest = [f.name for f in sorted_f[:2] if f.pct >= 60]
    weakest   = [f.name for f in sorted_f[-2:] if f.pct < 40]

    logger.info(
        "[ViralScore] video=%s platform=%s score=%.1f class=%s confidence=%.2f",
        video_id, platform, total, classification, confidence,
    )

    return ViralScoreResult(
        video_id=video_id,
        platform=platform,
        viral_score=total,
        confidence=confidence,
        classification=classification,
        factors=factors,
        strongest_factors=strongest,
        weakest_factors=weakest,
    )
