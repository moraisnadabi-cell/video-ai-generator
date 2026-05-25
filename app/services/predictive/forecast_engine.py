"""
Forecast Engine — pure probabilistic performance forecasting.

Predicts future content metrics using rolling exponential smoothing
and momentum-based extrapolation from historical video performance.

Design:
  - Pure function: no DB access
  - All outputs include confidence intervals
  - Confidence decays with forecast horizon (anti-overconfidence)
  - Minimum data requirements enforced before predictions are made
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MIN_VIDEOS = 5
_ALPHA = 0.3          # EMA smoothing factor
_HORIZON_DECAY = 0.08 # confidence decay per forecast step


@dataclass
class MetricForecast:
    metric: str
    current_value: float
    forecast_values: List[float]    # one per horizon step
    lower_bound: List[float]
    upper_bound: List[float]
    confidence: float
    trend: str                      # improving | stable | declining
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric":          self.metric,
            "current_value":   round(self.current_value, 4),
            "forecast_values": [round(v, 4) for v in self.forecast_values],
            "lower_bound":     [round(v, 4) for v in self.lower_bound],
            "upper_bound":     [round(v, 4) for v in self.upper_bound],
            "confidence":      round(self.confidence, 3),
            "trend":           self.trend,
            "explanation":     self.explanation,
        }


@dataclass
class PerformanceForecast:
    channel_id: str
    platform: str
    horizon_videos: int
    forecasts: List[MetricForecast] = field(default_factory=list)
    viral_probability: float = 0.0
    viral_confidence: float = 0.0
    growth_velocity: str = "unknown"  # accelerating | steady | decelerating | stalled
    overall_confidence: float = 0.0
    data_quality: str = "insufficient"  # insufficient | low | medium | high
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":        self.channel_id,
            "platform":          self.platform,
            "horizon_videos":    self.horizon_videos,
            "forecasts":         [f.to_dict() for f in self.forecasts],
            "viral_probability": round(self.viral_probability, 3),
            "viral_confidence":  round(self.viral_confidence, 3),
            "growth_velocity":   self.growth_velocity,
            "overall_confidence": round(self.overall_confidence, 3),
            "data_quality":      self.data_quality,
            "explanation":       self.explanation,
        }


# ── EMA helpers ───────────────────────────────────────────────────────────────

def _ema(values: List[float], alpha: float = _ALPHA) -> float:
    """Exponential moving average — most recent value has highest weight."""
    if not values:
        return 0.0
    result = values[0]
    for v in values[1:]:
        result = alpha * v + (1 - alpha) * result
    return result


def _momentum(values: List[float], window: int = 5) -> float:
    """Slope of the linear trend over the last `window` values. Normalized."""
    recent = values[-window:] if len(values) >= window else values
    if len(recent) < 2:
        return 0.0
    n = len(recent)
    x_mean = (n - 1) / 2
    y_mean = sum(recent) / n
    num = sum((i - x_mean) * (recent[i] - y_mean) for i in range(n))
    den = sum((i - x_mean) ** 2 for i in range(n))
    if den == 0 or y_mean == 0:
        return 0.0
    return (num / den) / y_mean  # relative slope


def _std(values: List[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))


def _trend_label(momentum: float) -> str:
    if momentum > 0.03:
        return "improving"
    if momentum < -0.03:
        return "declining"
    return "stable"


# ── Single metric forecaster ──────────────────────────────────────────────────

def _forecast_metric(
    values: List[float],
    metric: str,
    horizon: int,
    base_confidence: float,
) -> Optional[MetricForecast]:
    if len(values) < _MIN_VIDEOS:
        return None

    current = _ema(values)
    mom     = _momentum(values)
    sigma   = _std(values)
    trend   = _trend_label(mom)

    # Project forward using EMA + momentum extrapolation
    forecast_vals = []
    lower_vals    = []
    upper_vals    = []

    step_conf = base_confidence
    for step in range(1, horizon + 1):
        projected = current * (1 + mom * step)
        projected = max(0.0, projected)

        # Uncertainty grows with horizon
        step_conf = max(0.0, base_confidence - _HORIZON_DECAY * step)
        half_interval = sigma * (1.5 + step * 0.3) * (1 - step_conf)

        forecast_vals.append(projected)
        lower_vals.append(max(0.0, projected - half_interval))
        upper_vals.append(projected + half_interval)

    direction = "rise" if trend == "improving" else ("fall" if trend == "declining" else "remain stable")
    explanation = (
        f"{metric.replace('_', ' ').title()} is expected to {direction} "
        f"over the next {horizon} videos. "
        f"Current EMA: {current:.4f}, momentum: {mom:+.2%}."
    )

    return MetricForecast(
        metric=metric,
        current_value=current,
        forecast_values=forecast_vals,
        lower_bound=lower_vals,
        upper_bound=upper_vals,
        confidence=round(step_conf, 3),
        trend=trend,
        explanation=explanation,
    )


# ── Viral probability ─────────────────────────────────────────────────────────

def _estimate_viral_probability(
    performances: List[Dict[str, Any]],
) -> tuple[float, float]:
    """Return (probability, confidence)."""
    scores = [p["viral_score"] for p in performances if p.get("viral_score") is not None]
    if len(scores) < _MIN_VIDEOS:
        return 0.0, 0.0

    mean_score = sum(scores) / len(scores)
    trend = _momentum(scores)

    # Score ≥ 70 is considered viral territory
    viral_threshold = 70.0
    base_prob = min(1.0, max(0.0, (mean_score - 40) / 60))  # 40→0%, 100→100%
    trend_boost = trend * 0.3
    prob = min(1.0, max(0.0, base_prob + trend_boost))

    # Confidence from sample size and score stability
    stability = 1.0 - min(1.0, _std(scores) / max(mean_score, 1))
    conf = min(0.90, (len(scores) / 20) * 0.6 + stability * 0.4)
    return round(prob, 3), round(conf, 3)


# ── Data quality ──────────────────────────────────────────────────────────────

def _data_quality(n: int) -> str:
    if n < _MIN_VIDEOS:
        return "insufficient"
    if n < 10:
        return "low"
    if n < 20:
        return "medium"
    return "high"


# ── Growth velocity ───────────────────────────────────────────────────────────

def _growth_velocity(
    views_mom: float,
    eng_mom: float,
) -> str:
    avg = (views_mom + eng_mom) / 2
    if avg > 0.05:
        return "accelerating"
    if avg > 0.01:
        return "steady"
    if avg > -0.03:
        return "decelerating"
    return "stalled"


# ── Public API ────────────────────────────────────────────────────────────────

def forecast(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    horizon: int = 10,
) -> PerformanceForecast:
    """
    Predict future performance metrics for the next `horizon` videos.
    Performances must be sorted newest-first.
    Returns PerformanceForecast (pure, no DB writes).
    """
    n = len(video_performances)
    quality = _data_quality(n)

    result = PerformanceForecast(
        channel_id=channel_id,
        platform=platform,
        horizon_videos=horizon,
        data_quality=quality,
    )

    if n < _MIN_VIDEOS:
        result.explanation = (
            f"Insufficient data for forecasting: {n} videos available, "
            f"minimum {_MIN_VIDEOS} required."
        )
        return result

    # Base confidence from data quality
    base_conf = {"low": 0.45, "medium": 0.65, "high": 0.82}.get(quality, 0.50)

    metrics_map = {
        "completion_rate":  "completion_rate",
        "engagement_rate":  "engagement_rate",
        "viral_score":      "viral_score",
    }

    views_values: List[float] = []
    eng_values:   List[float] = []

    for key, label in metrics_map.items():
        vals = [p[key] for p in video_performances if p.get(key) is not None]
        if key == "engagement_rate":
            eng_values = vals
        fc = _forecast_metric(vals, label, horizon, base_conf)
        if fc:
            result.forecasts.append(fc)

    views_values = [p.get("views", 0) or 0 for p in video_performances]
    views_fc = _forecast_metric(views_values, "views", horizon, base_conf)
    if views_fc:
        result.forecasts.append(views_fc)

    viral_prob, viral_conf = _estimate_viral_probability(video_performances)
    result.viral_probability = viral_prob
    result.viral_confidence  = viral_conf

    views_mom = _momentum(views_values) if views_values else 0.0
    eng_mom   = _momentum(eng_values)   if eng_values   else 0.0
    result.growth_velocity = _growth_velocity(views_mom, eng_mom)

    avg_conf = (
        sum(f.confidence for f in result.forecasts) / len(result.forecasts)
        if result.forecasts else 0.0
    )
    result.overall_confidence = round(avg_conf, 3)

    result.explanation = (
        f"Forecast based on {n} videos ({quality} data quality). "
        f"Growth velocity: {result.growth_velocity}. "
        f"Viral probability: {viral_prob:.0%} (confidence {viral_conf:.0%})."
    )

    logger.debug(
        "[ForecastEngine] channel=%s metrics=%d velocity=%s viral_prob=%.2f",
        channel_id, len(result.forecasts), result.growth_velocity, viral_prob,
    )
    return result
