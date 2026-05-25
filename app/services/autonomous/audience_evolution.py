"""
Audience Evolution Detector.

Detects shifts in audience behaviour over time — hook saturation,
changing completion patterns, and engagement drift.

All functions are pure — no DB access.

Input:
  video_performances: [{viral_score, hook_type, completion_rate, engagement_rate,
                        duration_seconds, published_at}]
  platform: str
  channel_id: str
"""
from __future__ import annotations
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_SATURATION_THRESHOLD  = 4     # same hook style N times in a row = saturation risk
_FATIGUE_SLOPE_TRIGGER = -0.4  # completion or engagement slope < this = fatigue


@dataclass
class AudienceEvolutionResult:
    analysis_period_days:    float
    hook_saturation_detected: bool
    completion_trend:        str   # improving | stable | declining
    engagement_trend:        str   # improving | stable | declining
    pacing_adaptation_needed: bool
    audience_fatigue_level:  str   # none | low | medium | high
    recommended_adaptations: List[str]
    insights:                List[str]


def _safe_mean(vals: List[float]) -> float:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else 0.0


def _linear_slope(values: List[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    xs = list(range(n))
    mx = sum(xs) / n
    my = sum(values) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, values))
    den = sum((x - mx) ** 2 for x in xs)
    return num / den if den else 0.0


def _trend_label(slope: float) -> str:
    if slope > 0.3:
        return "improving"
    elif slope < -0.3:
        return "declining"
    return "stable"


def _sort_by_date(videos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def _key(v: Dict[str, Any]):
        pa = v.get("published_at")
        if pa is None:
            return datetime.min.replace(tzinfo=timezone.utc)
        return pa
    return sorted(videos, key=_key)


def _detect_hook_saturation(videos: List[Dict[str, Any]]) -> bool:
    """Returns True if the same hook type appears N consecutive times."""
    hooks = [v.get("hook_type", "unknown") for v in videos]
    if len(hooks) < _SATURATION_THRESHOLD:
        return False

    recent = hooks[-_SATURATION_THRESHOLD:]
    return len(set(recent)) == 1


def _fatigue_level(comp_slope: float, eng_slope: float) -> str:
    score = 0
    if comp_slope < _FATIGUE_SLOPE_TRIGGER:
        score += 1
    if comp_slope < _FATIGUE_SLOPE_TRIGGER * 2:
        score += 1
    if eng_slope < _FATIGUE_SLOPE_TRIGGER:
        score += 1
    if eng_slope < _FATIGUE_SLOPE_TRIGGER * 2:
        score += 1

    if score == 0:
        return "none"
    elif score == 1:
        return "low"
    elif score == 2:
        return "medium"
    return "high"


def _pacing_needed(videos: List[Dict[str, Any]], comp_slope: float) -> bool:
    """Pacing adaptation needed if completion is declining on long-form content."""
    if comp_slope >= 0:
        return False
    durations = [float(v.get("duration_seconds", 0)) for v in videos if v.get("duration_seconds")]
    avg_dur = _safe_mean(durations)
    return avg_dur > 45  # over 45s average and declining completion


def _adaptations(
    saturation: bool,
    comp_trend: str,
    eng_trend: str,
    pacing_needed: bool,
    fatigue_level: str,
    platform: str,
) -> List[str]:
    recs: List[str] = []

    if saturation:
        recs.append("Rotate hook styles immediately — same style used too many times in a row.")

    if comp_trend == "declining":
        recs.append("Completion rate is falling — shorten intros and front-load value.")
    elif comp_trend == "improving":
        recs.append("Completion improving — current editing rhythm is working, maintain it.")

    if eng_trend == "declining":
        recs.append("Engagement declining — add stronger calls-to-action mid and end-video.")

    if pacing_needed:
        recs.append("Switch to faster pacing or tighter cuts — audience attention span shortening.")

    if fatigue_level == "high":
        recs.append("High audience fatigue detected — take a format break or try a completely new style.")
    elif fatigue_level == "medium":
        recs.append("Moderate fatigue signals — introduce one new element (topic, visual style, or format).")

    if platform == "tiktok" and comp_trend == "declining":
        recs.append("On TikTok, reduce video length to under 30 seconds to re-engage the algorithm.")

    return recs


def analyse(
    video_performances: List[Dict[str, Any]],
    platform: str,
    channel_id: str,
) -> AudienceEvolutionResult:
    p = platform.lower()
    insights: List[str] = []

    if len(video_performances) < 3:
        return AudienceEvolutionResult(
            analysis_period_days=0.0,
            hook_saturation_detected=False,
            completion_trend="insufficient_data",
            engagement_trend="insufficient_data",
            pacing_adaptation_needed=False,
            audience_fatigue_level="none",
            recommended_adaptations=[
                "Publish at least 3 videos before audience evolution can be assessed."
            ],
            insights=["Not enough data for audience evolution analysis."],
        )

    sorted_vids = _sort_by_date(video_performances)

    # Analysis period
    dates = [v.get("published_at") for v in sorted_vids if v.get("published_at")]
    span_days = 0.0
    if len(dates) >= 2:
        span_days = (dates[-1] - dates[0]).total_seconds() / 86400

    # Slope on completions and engagement
    comps = [float(v.get("completion_rate", 0)) for v in sorted_vids if v.get("completion_rate") is not None]
    engs  = [float(v.get("engagement_rate", 0)) for v in sorted_vids if v.get("engagement_rate") is not None]
    comp_slope = _linear_slope(comps) if len(comps) >= 3 else 0.0
    eng_slope  = _linear_slope(engs)  if len(engs)  >= 3 else 0.0

    comp_trend = _trend_label(comp_slope)
    eng_trend  = _trend_label(eng_slope)

    saturation    = _detect_hook_saturation(sorted_vids)
    pacing_needed = _pacing_needed(sorted_vids, comp_slope)
    fatigue       = _fatigue_level(comp_slope, eng_slope)
    adaptations   = _adaptations(saturation, comp_trend, eng_trend, pacing_needed, fatigue, p)

    # Insights
    insights.append(f"Analysis covers {span_days:.0f} days and {len(video_performances)} video(s).")
    insights.append(f"Completion trend: {comp_trend}. Engagement trend: {eng_trend}.")
    if saturation:
        insights.append("Hook style saturation detected — audience may be tiring of current format.")
    if fatigue in ("medium", "high"):
        insights.append(f"Audience fatigue level: {fatigue} — adaptation recommended.")

    logger.info(
        "[AudienceEvolution] channel=%s platform=%s fatigue=%s comp_trend=%s eng_trend=%s",
        channel_id, p, fatigue, comp_trend, eng_trend,
    )

    return AudienceEvolutionResult(
        analysis_period_days=round(span_days, 1),
        hook_saturation_detected=saturation,
        completion_trend=comp_trend,
        engagement_trend=eng_trend,
        pacing_adaptation_needed=pacing_needed,
        audience_fatigue_level=fatigue,
        recommended_adaptations=adaptations,
        insights=insights,
    )
