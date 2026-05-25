"""
Strategic Planner — pure long-term growth planning engine.

Generates 7 / 30 / 90-day plans from historical performance,
predictive signals, risk assessments, and saturation state.

Design:
  - Pure function: no DB access
  - Explainable plans with prioritized initiatives
  - Risk-aware: plans adapt based on current risk level
  - Confidence-gated: low-data channels get conservative plans
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

HORIZONS = {7: "short", 30: "medium", 90: "long"}

# Minimum confidence to include an initiative
_CONF_THRESHOLD = 0.35


@dataclass
class StrategicInitiative:
    initiative_id: str
    title: str
    description: str
    horizon_days: int
    priority: str        # critical | high | medium | low
    confidence: float
    expected_impact: str # high | medium | low
    risk_level: str      # low | medium | high
    action_steps: List[str]
    success_metric: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "initiative_id":   self.initiative_id,
            "title":           self.title,
            "description":     self.description,
            "horizon_days":    self.horizon_days,
            "priority":        self.priority,
            "confidence":      round(self.confidence, 3),
            "expected_impact": self.expected_impact,
            "risk_level":      self.risk_level,
            "action_steps":    self.action_steps,
            "success_metric":  self.success_metric,
        }


@dataclass
class StrategicPlan:
    channel_id: str
    platform: str
    horizon_days: int
    horizon_label: str
    initiatives: List[StrategicInitiative] = field(default_factory=list)
    overall_direction: str = "maintain"
    risk_stance: str = "balanced"          # conservative | balanced | aggressive
    confidence: float = 0.0
    data_quality: str = "insufficient"
    anti_overoptimization: bool = False    # True = plan includes stabilization buffer
    explanation: str = ""

    def critical_initiatives(self) -> List[StrategicInitiative]:
        return [i for i in self.initiatives if i.priority in ("critical", "high")]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":            self.channel_id,
            "platform":              self.platform,
            "horizon_days":          self.horizon_days,
            "horizon_label":         self.horizon_label,
            "initiatives":           [i.to_dict() for i in self.initiatives],
            "critical_initiatives":  [i.to_dict() for i in self.critical_initiatives()],
            "overall_direction":     self.overall_direction,
            "risk_stance":           self.risk_stance,
            "confidence":            round(self.confidence, 3),
            "data_quality":          self.data_quality,
            "anti_overoptimization": self.anti_overoptimization,
            "explanation":           self.explanation,
        }


# ── Initiative library ────────────────────────────────────────────────────────

def _initiative(
    iid: str,
    title: str,
    desc: str,
    horizon: int,
    priority: str,
    confidence: float,
    impact: str,
    risk: str,
    steps: List[str],
    metric: str,
) -> StrategicInitiative:
    return StrategicInitiative(
        initiative_id=iid,
        title=title,
        description=desc,
        horizon_days=horizon,
        priority=priority,
        confidence=confidence,
        expected_impact=impact,
        risk_level=risk,
        action_steps=steps,
        success_metric=metric,
    )


def _build_initiatives(
    channel_id: str,
    platform: str,
    horizon: int,
    context: Dict[str, Any],
    base_conf: float,
) -> List[StrategicInitiative]:
    """
    Build initiatives based on context signals from predictive/realtime layers.
    context keys: risk_level, saturation_level, growth_velocity, viral_prob,
                  fatigue_level, dominant_trend, overall_direction
    """
    risk       = context.get("risk_level", "low")
    saturation = context.get("saturation_level", "none")
    velocity   = context.get("growth_velocity", "steady")
    viral_p    = context.get("viral_probability", 0.0)
    fatigue    = context.get("fatigue_level", "low")
    trend      = context.get("dominant_trend", "stable")
    direction  = context.get("overall_direction", "maintain")

    result: List[StrategicInitiative] = []

    # ── Always include: hook diversity
    hook_priority = "high" if saturation in ("high", "critical") else "medium"
    result.append(_initiative(
        "hook_diversity",
        "Expand Hook Repertoire",
        "Test 2–3 new hook styles to prevent audience desensitization.",
        horizon,
        hook_priority,
        base_conf,
        "medium",
        "low",
        [
            "Identify top 2 performing hook patterns from last 20 videos.",
            "Draft 3 alternative hook openings for next content batch.",
            f"Test each hook over {max(2, horizon // 15)} video cycles.",
        ],
        "Hook diversity score ≥ 60% within plan horizon.",
    ))

    # ── Retention stabilization (if declining or risky)
    if risk in ("high", "critical") or fatigue in ("high", "critical"):
        result.append(_initiative(
            "retention_recovery",
            "Retention Recovery Sprint",
            "Prioritize completion-rate improvement before scaling.",
            min(horizon, 30),
            "critical",
            min(base_conf + 0.10, 0.90),
            "high",
            "medium",
            [
                "Shorten videos by 20–30% to improve pacing.",
                "Move most valuable content to first 15 seconds.",
                "Reduce sub-optimal content variants in next upload batch.",
            ],
            "Completion rate ≥ 50% within 2 weeks.",
        ))

    # ── Viral push (if growth accelerating and viral prob high)
    if velocity == "accelerating" and viral_p > 0.55 and horizon >= 14:
        result.append(_initiative(
            "viral_amplification",
            "Viral Amplification Window",
            "Capitalize on current momentum with higher-frequency testing.",
            min(horizon, 30),
            "high",
            min(base_conf + 0.08, 0.88),
            "high",
            "medium",
            [
                "Increase publish frequency by 20% while momentum holds.",
                "Replicate top-3 structural patterns from viral content.",
                "Run A/B hook experiment on every 3rd upload.",
            ],
            "Viral score ≥ 70 on ≥30% of uploads within plan horizon.",
        ))

    # ── Platform-specific pacing (30+ day plans)
    if horizon >= 30:
        result.append(_initiative(
            "pacing_optimization",
            "Platform Pacing Optimization",
            f"Tune content duration and pacing for {platform} algorithm preferences.",
            horizon,
            "medium",
            base_conf,
            "medium",
            "low",
            [
                f"Benchmark top-10 {platform} videos in your niche for duration.",
                "Adjust content duration to within ±10% of niche average.",
                "Test tighter pacing in first 30% of content.",
            ],
            f"Completion rate improvement of ≥5% vs baseline on {platform}.",
        ))

    # ── Trend riding (if trend is growing)
    if trend in ("growing", "stable") and horizon >= 14:
        result.append(_initiative(
            "trend_capture",
            "Emerging Trend Capture",
            "Align content themes with detected growing momentum signals.",
            min(horizon, 30),
            "medium",
            max(base_conf - 0.05, 0.30),
            "medium",
            "low",
            [
                "Identify top momentum metric from trend forecast.",
                "Plan 2–3 content pieces aligned with trending theme.",
                "Track viral score for trend-aligned content vs baseline.",
            ],
            "Trend-aligned content scores ≥10% above non-aligned baseline.",
        ))

    # ── Long-horizon: audience diversification (90-day plans)
    if horizon >= 60:
        result.append(_initiative(
            "audience_diversification",
            "Audience Segment Diversification",
            "Expand content reach to adjacent audience segments.",
            horizon,
            "medium",
            max(base_conf - 0.10, 0.30),
            "medium",
            "medium",
            [
                "Identify 2 adjacent audience demographics from analytics.",
                "Produce 1 content series targeting new segment per month.",
                "Track cross-segment engagement uplift.",
            ],
            "New segment engagement ≥ 5% of total channel views.",
        ))
        result.append(_initiative(
            "consistency_compounding",
            "Upload Consistency Compounding",
            "Establish reliable upload cadence to compound algorithmic favor.",
            horizon,
            "medium",
            base_conf,
            "high",
            "low",
            [
                "Commit to fixed posting schedule (e.g., 3x/week).",
                "Build a 2-week content buffer before schedule starts.",
                "Track algorithm reach changes over 60-day period.",
            ],
            "≥90% schedule adherence over 90-day period.",
        ))

    # Anti-overoptimization buffer: always add a stability initiative
    result.append(_initiative(
        "stability_window",
        "Strategic Stability Window",
        "Reserve 20% of content slots for proven formats without optimization pressure.",
        horizon,
        "low",
        base_conf,
        "low",
        "low",
        [
            "Designate 1 in 5 uploads as a 'stable baseline' video.",
            "Do not A/B test or alter format for stability videos.",
            "Use these as performance control group.",
        ],
        "Stable baseline videos maintain ≥95% of historical average metrics.",
    ))

    # Filter by confidence threshold
    return [i for i in result if i.confidence >= _CONF_THRESHOLD]


# ── Risk stance ───────────────────────────────────────────────────────────────

def _risk_stance(risk_level: str, velocity: str) -> str:
    if risk_level in ("high", "critical"):
        return "conservative"
    if risk_level == "low" and velocity == "accelerating":
        return "aggressive"
    return "balanced"


# ── Public API ────────────────────────────────────────────────────────────────

def plan(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    horizon_days: int = 30,
    context: Optional[Dict[str, Any]] = None,
) -> StrategicPlan:
    """
    Generate a strategic plan for the given horizon.
    context: optional dict of predictive/realtime signals.
    Performances sorted newest-first.
    Returns StrategicPlan (pure, no DB writes).
    """
    if horizon_days not in HORIZONS:
        horizon_days = min(HORIZONS.keys(), key=lambda h: abs(h - horizon_days))

    n = len(video_performances)
    quality = "insufficient" if n < 5 else ("low" if n < 10 else ("medium" if n < 20 else "high"))
    base_conf = {"insufficient": 0.30, "low": 0.45, "medium": 0.62, "high": 0.78}.get(quality, 0.40)

    ctx = context or {}
    if not ctx and video_performances:
        recent = video_performances[:10]
        avg_comp = sum(p.get("completion_rate") or 0 for p in recent) / len(recent)
        ctx = {
            "risk_level":         "medium" if avg_comp < 0.40 else "low",
            "saturation_level":   "none",
            "growth_velocity":    "steady",
            "viral_probability":  0.0,
            "fatigue_level":      "low",
            "dominant_trend":     "stable",
            "overall_direction":  "maintain",
        }

    risk_level = ctx.get("risk_level", "low")
    velocity   = ctx.get("growth_velocity", "steady")

    initiatives = _build_initiatives(channel_id, platform, horizon_days, ctx, base_conf)
    initiatives.sort(
        key=lambda i: {"critical": 4, "high": 3, "medium": 2, "low": 1}.get(i.priority, 1),
        reverse=True,
    )

    anti_over = (len([i for i in initiatives if i.priority in ("critical", "high")]) >= 3)

    sp = StrategicPlan(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        horizon_label=HORIZONS.get(horizon_days, "medium"),
        initiatives=initiatives,
        overall_direction=ctx.get("overall_direction", "maintain"),
        risk_stance=_risk_stance(risk_level, velocity),
        confidence=round(base_conf, 3),
        data_quality=quality,
        anti_overoptimization=anti_over,
        explanation=(
            f"{horizon_days}-day strategic plan for {platform} "
            f"({quality} data quality, {len(initiatives)} initiatives). "
            f"Risk stance: {_risk_stance(risk_level, velocity)}. "
            + ("Anti-overoptimization buffer applied." if anti_over else "")
        ),
    )

    logger.debug(
        "[StrategicPlanner] channel=%s horizon=%d initiatives=%d stance=%s",
        channel_id, horizon_days, len(initiatives), sp.risk_stance,
    )
    return sp
