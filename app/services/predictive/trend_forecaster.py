"""
Trend Forecast Engine — pure service.

Forecasts emerging content trends and estimates momentum
continuation windows using time-series analysis on performance history.

Design:
  - Pure function: no DB access
  - Momentum-based forecasting (not hallucination)
  - Decay modeling for trend lifespan estimation
  - Explainable confidence scoring
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MIN_VIDEOS = 8
_WINDOW     = 8


@dataclass
class TrendSignal:
    signal_type: str       # emerging | accelerating | peaking | decaying | expired
    metric: str
    momentum: float        # relative slope, signed
    momentum_confidence: float
    estimated_videos_remaining: Optional[int]  # None = indeterminate
    opportunity_window: str                    # "active" | "closing" | "closed" | "early"
    description: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "signal_type":                self.signal_type,
            "metric":                     self.metric,
            "momentum":                   round(self.momentum, 3),
            "momentum_confidence":        round(self.momentum_confidence, 3),
            "estimated_videos_remaining": self.estimated_videos_remaining,
            "opportunity_window":         self.opportunity_window,
            "description":                self.description,
        }


@dataclass
class TrendForecast:
    channel_id: str
    platform: str
    signals: List[TrendSignal] = field(default_factory=list)
    dominant_trend_state: str = "unknown"  # growing | stable | declining | mixed
    best_opportunity: Optional[str] = None
    overall_confidence: float = 0.0
    data_quality: str = "insufficient"
    explanation: str = ""

    def active_signals(self) -> List[TrendSignal]:
        return [s for s in self.signals if s.opportunity_window in ("active", "early")]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":           self.channel_id,
            "platform":             self.platform,
            "signals":              [s.to_dict() for s in self.signals],
            "active_signals":       [s.to_dict() for s in self.active_signals()],
            "dominant_trend_state": self.dominant_trend_state,
            "best_opportunity":     self.best_opportunity,
            "overall_confidence":   round(self.overall_confidence, 3),
            "data_quality":         self.data_quality,
            "explanation":          self.explanation,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _slope(values: List[float]) -> float:
    """Linear regression slope, normalized by mean."""
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2
    y_mean = _mean(values)
    num = sum((i - x_mean) * (values[i] - y_mean) for i in range(n))
    den = sum((i - x_mean) ** 2 for i in range(n))
    if den == 0 or y_mean == 0:
        return 0.0
    return (num / den) / y_mean


def _slope_confidence(values: List[float]) -> float:
    n = len(values)
    if n < 4:
        return 0.0
    slope_mag = abs(_slope(values))
    # R² proxy from explained vs total variance
    y_mean = _mean(values)
    total_var = sum((v - y_mean) ** 2 for v in values)
    if total_var == 0:
        return 0.0
    x_mean = (n - 1) / 2
    predicted = [y_mean + _slope(values) * y_mean * (i - x_mean) for i in range(n)]
    residual_var = sum((values[i] - predicted[i]) ** 2 for i in range(n))
    r2 = max(0.0, 1.0 - residual_var / total_var)
    conf = r2 * 0.7 + min(n / 20, 1.0) * 0.3
    return round(min(0.90, conf), 3)


def _signal_type(momentum: float, accel: float) -> str:
    if momentum > 0.10 and accel > 0:
        return "accelerating"
    if momentum > 0.04:
        return "emerging"
    if abs(momentum) <= 0.04:
        return "peaking"
    if momentum < -0.04 and accel < 0:
        return "decaying"
    return "expired"


def _opportunity_window(signal_type: str, momentum: float) -> str:
    mapping = {
        "emerging":      "early",
        "accelerating":  "active",
        "peaking":       "closing",
        "decaying":      "closed",
        "expired":       "closed",
    }
    return mapping.get(signal_type, "closed")


def _videos_remaining(signal_type: str, momentum: float) -> Optional[int]:
    """Rough estimate of videos before trend reverses."""
    if signal_type in ("decaying", "expired"):
        return 0
    if signal_type == "peaking":
        return 3
    if signal_type == "accelerating":
        return int(min(30, max(5, abs(momentum) * 150)))
    if signal_type == "emerging":
        return int(min(20, max(8, abs(momentum) * 100)))
    return None


# ── Public API ────────────────────────────────────────────────────────────────

def forecast(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    window: int = _WINDOW,
) -> TrendForecast:
    """
    Forecast trend momentum and opportunity windows for the channel.
    Performances sorted newest-first.
    Returns TrendForecast (pure, no DB writes).
    """
    n = len(video_performances)

    if n < _MIN_VIDEOS:
        return TrendForecast(
            channel_id=channel_id,
            platform=platform,
            data_quality="insufficient",
            explanation=f"Need at least {_MIN_VIDEOS} videos, have {n}.",
        )

    quality = "low" if n < 12 else ("medium" if n < 25 else "high")
    base_conf = {"low": 0.42, "medium": 0.62, "high": 0.78}.get(quality, 0.50)

    # Chronological order for trend analysis
    chrono = list(reversed(video_performances))

    def vals(key: str) -> List[float]:
        v = [p[key] for p in chrono if p.get(key) is not None]
        return v[-window:] if len(v) > window else v

    signals: List[TrendSignal] = []
    metrics = [
        ("viral_score",     "viral score momentum"),
        ("completion_rate", "retention momentum"),
        ("engagement_rate", "engagement momentum"),
    ]

    for key, label in metrics:
        v = vals(key)
        if len(v) < 4:
            continue

        mom  = _slope(v)
        conf = _slope_confidence(v)
        if conf < 0.30:
            continue

        # Acceleration: compare slope of first half vs second half
        mid  = len(v) // 2
        mom1 = _slope(v[:mid]) if mid >= 2 else 0.0
        mom2 = _slope(v[mid:]) if (len(v) - mid) >= 2 else 0.0
        accel = mom2 - mom1

        stype   = _signal_type(mom, accel)
        owindow = _opportunity_window(stype, mom)
        remaining = _videos_remaining(stype, mom)

        signals.append(TrendSignal(
            signal_type=stype,
            metric=key,
            momentum=round(mom, 4),
            momentum_confidence=conf,
            estimated_videos_remaining=remaining,
            opportunity_window=owindow,
            description=(
                f"{label.title()}: {stype} "
                f"(momentum {mom:+.2%}/video, confidence {conf:.0%}). "
                + (f"Est. {remaining} videos remaining." if remaining is not None else "")
            ),
        ))

    # Dominant trend state
    active  = [s for s in signals if s.opportunity_window in ("active", "early")]
    closing = [s for s in signals if s.opportunity_window == "closing"]
    closed  = [s for s in signals if s.opportunity_window == "closed"]

    if len(active) >= 2:
        dominant = "growing"
    elif len(closing) >= 2 or (closing and not active):
        dominant = "declining"
    elif active:
        dominant = "stable"
    else:
        dominant = "mixed" if signals else "unknown"

    # Best opportunity
    best_signal = max(
        [s for s in signals if s.opportunity_window in ("active", "early")],
        key=lambda s: s.momentum * s.momentum_confidence,
        default=None,
    )
    best = best_signal.metric if best_signal else None

    avg_conf = _mean([s.momentum_confidence for s in signals]) if signals else 0.0

    tf = TrendForecast(
        channel_id=channel_id,
        platform=platform,
        signals=signals,
        dominant_trend_state=dominant,
        best_opportunity=best,
        overall_confidence=round(min(avg_conf, base_conf), 3),
        data_quality=quality,
        explanation=(
            f"Trend analysis based on {n} videos ({quality} quality). "
            f"Dominant state: {dominant}. "
            f"Active opportunities: {len(active)}. "
            + (f"Best metric: {best}." if best else "No active opportunities detected.")
        ),
    )

    logger.debug(
        "[TrendForecaster] channel=%s dominant=%s signals=%d best=%s",
        channel_id, dominant, len(signals), best,
    )
    return tf
