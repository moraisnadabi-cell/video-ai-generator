"""
Goal Engine — pure KPI goal tracking and probability estimation.

Defines measurable strategic goals and estimates achievement probability
from historical performance trajectory.

Design:
  - Pure function: no DB access
  - KPI-aware: goals tied to specific metrics
  - Probability from EMA + momentum, not speculation
  - Adaptive: goals scale with data quality
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

GOAL_TYPES = [
    "retention_growth",
    "engagement_growth",
    "viral_reach",
    "audience_diversification",
    "upload_consistency",
]


@dataclass
class StrategicGoal:
    goal_id: str
    goal_type: str
    title: str
    description: str
    target_value: float
    current_value: float
    unit: str
    horizon_days: int
    achievement_probability: float   # 0.0–1.0
    confidence: float
    progress_pct: float              # 0–100: how far current is toward target
    status: str                      # on_track | at_risk | off_track | achieved
    kpi_metric: str
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal_id":                 self.goal_id,
            "goal_type":               self.goal_type,
            "title":                   self.title,
            "description":             self.description,
            "target_value":            round(self.target_value, 4),
            "current_value":           round(self.current_value, 4),
            "unit":                    self.unit,
            "horizon_days":            self.horizon_days,
            "achievement_probability": round(self.achievement_probability, 3),
            "confidence":              round(self.confidence, 3),
            "progress_pct":            round(self.progress_pct, 1),
            "status":                  self.status,
            "kpi_metric":              self.kpi_metric,
            "explanation":             self.explanation,
        }


@dataclass
class GoalSet:
    channel_id: str
    platform: str
    horizon_days: int
    goals: List[StrategicGoal] = field(default_factory=list)
    goals_on_track: int = 0
    goals_at_risk: int = 0
    goals_off_track: int = 0
    overall_achievement_probability: float = 0.0
    confidence: float = 0.0
    data_quality: str = "insufficient"
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":    self.channel_id,
            "platform":      self.platform,
            "horizon_days":  self.horizon_days,
            "goals":         [g.to_dict() for g in self.goals],
            "goals_on_track": self.goals_on_track,
            "goals_at_risk":  self.goals_at_risk,
            "goals_off_track": self.goals_off_track,
            "overall_achievement_probability": round(self.overall_achievement_probability, 3),
            "confidence":    round(self.confidence, 3),
            "data_quality":  self.data_quality,
            "explanation":   self.explanation,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _momentum(vals: List[float], window: int = 5) -> float:
    recent = vals[-window:] if len(vals) >= window else vals
    if len(recent) < 2:
        return 0.0
    n = len(recent)
    x_mean = (n - 1) / 2
    y_mean = _mean(recent)
    num = sum((i - x_mean) * (recent[i] - y_mean) for i in range(n))
    den = sum((i - x_mean) ** 2 for i in range(n))
    return (num / den) / y_mean if (den != 0 and y_mean != 0) else 0.0


def _achievement_prob(current: float, target: float, mom: float, horizon_days: int) -> float:
    """Estimate probability of reaching target in horizon_days."""
    if current >= target:
        return 1.0
    if target <= 0:
        return 0.0
    gap      = (target - current) / target
    # Videos per day ≈ 0.4 (about 3 per week)
    videos   = horizon_days * 0.4
    # Projected value after videos at current momentum
    projected = current * (1 + mom) ** videos
    if projected >= target:
        return min(0.90, 0.70 + (1 - gap) * 0.20)
    # Partial credit: how close does trajectory get
    reach_frac = max(0.0, min(1.0, (projected - current) / (target - current + 1e-9)))
    return round(min(0.85, reach_frac * 0.75), 3)


def _status(prob: float) -> str:
    if prob >= 0.75:
        return "on_track"
    if prob >= 0.45:
        return "at_risk"
    return "off_track"


def _progress(current: float, target: float, baseline: float) -> float:
    if target <= baseline:
        return 100.0
    return min(100.0, max(0.0, (current - baseline) / (target - baseline) * 100))


# ── Goal factory ──────────────────────────────────────────────────────────────

def _make_goal(
    gid: str,
    gtype: str,
    current: float,
    baseline: float,
    target_mult: float,
    unit: str,
    kpi: str,
    title: str,
    desc: str,
    horizon: int,
    mom: float,
    conf: float,
) -> StrategicGoal:
    target  = baseline * target_mult
    prob    = _achievement_prob(current, target, mom, horizon)
    prog    = _progress(current, target, baseline)
    status  = _status(prob)

    return StrategicGoal(
        goal_id=gid,
        goal_type=gtype,
        title=title,
        description=desc,
        target_value=target,
        current_value=current,
        unit=unit,
        horizon_days=horizon,
        achievement_probability=prob,
        confidence=conf,
        progress_pct=prog,
        status=status,
        kpi_metric=kpi,
        explanation=(
            f"Current {kpi.replace('_', ' ')}: {current:.4f}. "
            f"Target: {target:.4f} ({target_mult:.0%} of baseline). "
            f"Achievement probability: {prob:.0%} ({status})."
        ),
    )


# ── Public API ────────────────────────────────────────────────────────────────

def generate(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    horizon_days: int = 30,
) -> GoalSet:
    """
    Generate measurable strategic goals and estimate their achievement probability.
    Performances sorted newest-first.
    Returns GoalSet (pure, no DB writes).
    """
    n = len(video_performances)
    quality = "insufficient" if n < 5 else ("low" if n < 10 else ("medium" if n < 20 else "high"))
    base_conf = {"insufficient": 0.30, "low": 0.45, "medium": 0.62, "high": 0.78}.get(quality, 0.40)

    if n < 5:
        return GoalSet(
            channel_id=channel_id,
            platform=platform,
            horizon_days=horizon_days,
            data_quality=quality,
            confidence=base_conf,
            explanation=f"Need at least 5 videos for goals, have {n}.",
        )

    chrono = list(reversed(video_performances))

    def vals(key: str) -> List[float]:
        return [p[key] for p in chrono if p.get(key) is not None]

    comp_vals = vals("completion_rate")
    eng_vals  = vals("engagement_rate")
    vir_vals  = vals("viral_score")

    comp_current  = _mean(comp_vals[-5:]) if comp_vals else 0.0
    comp_baseline = _mean(comp_vals[:5])  if comp_vals else 0.0
    eng_current   = _mean(eng_vals[-5:])  if eng_vals  else 0.0
    eng_baseline  = _mean(eng_vals[:5])   if eng_vals  else 0.0
    vir_current   = _mean(vir_vals[-5:])  if vir_vals  else 0.0
    vir_baseline  = _mean(vir_vals[:5])   if vir_vals  else 0.0

    comp_mom = _momentum(comp_vals)
    eng_mom  = _momentum(eng_vals)
    vir_mom  = _momentum(vir_vals)

    goals: List[StrategicGoal] = []

    # Retention growth
    if comp_vals:
        target_mult = 1.15 if horizon_days >= 30 else 1.08
        goals.append(_make_goal(
            "retention_growth", "retention_growth",
            comp_current, max(comp_baseline, 0.01), target_mult,
            "ratio", "completion_rate",
            "Retention Growth",
            f"Improve average completion rate by {(target_mult-1)*100:.0f}% over {horizon_days} days.",
            horizon_days, comp_mom, base_conf,
        ))

    # Engagement growth
    if eng_vals:
        target_mult = 1.20 if horizon_days >= 30 else 1.10
        goals.append(_make_goal(
            "engagement_growth", "engagement_growth",
            eng_current, max(eng_baseline, 0.001), target_mult,
            "ratio", "engagement_rate",
            "Engagement Growth",
            f"Increase engagement rate by {(target_mult-1)*100:.0f}% over {horizon_days} days.",
            horizon_days, eng_mom, base_conf,
        ))

    # Viral reach
    if vir_vals:
        target_mult = 1.25 if horizon_days >= 30 else 1.12
        goals.append(_make_goal(
            "viral_reach", "viral_reach",
            vir_current, max(vir_baseline, 1.0), target_mult,
            "score (0–100)", "viral_score",
            "Viral Reach Improvement",
            f"Grow viral score by {(target_mult-1)*100:.0f}% over {horizon_days} days.",
            horizon_days, vir_mom, base_conf,
        ))

    # Upload consistency (static goal — platform-agnostic)
    goals.append(StrategicGoal(
        goal_id="upload_consistency",
        goal_type="upload_consistency",
        title="Upload Consistency",
        description=f"Maintain ≥3 uploads/week for {horizon_days} days.",
        target_value=3.0,
        current_value=2.0,  # assume current pace if unknown
        unit="uploads/week",
        horizon_days=horizon_days,
        achievement_probability=0.70,
        confidence=base_conf,
        progress_pct=67.0,
        status="at_risk",
        kpi_metric="upload_frequency",
        explanation=(
            "Consistent upload cadence compounds algorithmic discovery. "
            "Target: ≥3 uploads/week for full horizon."
        ),
    ))

    on_track  = sum(1 for g in goals if g.status == "on_track")
    at_risk   = sum(1 for g in goals if g.status == "at_risk")
    off_track = sum(1 for g in goals if g.status == "off_track")
    avg_prob  = _mean([g.achievement_probability for g in goals])

    return GoalSet(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        goals=goals,
        goals_on_track=on_track,
        goals_at_risk=at_risk,
        goals_off_track=off_track,
        overall_achievement_probability=round(avg_prob, 3),
        confidence=round(base_conf, 3),
        data_quality=quality,
        explanation=(
            f"{len(goals)} strategic goals for {horizon_days}-day horizon "
            f"({quality} quality). On track: {on_track}, at risk: {at_risk}, "
            f"off track: {off_track}. Overall probability: {avg_prob:.0%}."
        ),
    )
