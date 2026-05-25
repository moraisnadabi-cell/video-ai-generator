"""
Audience Prediction Engine — pure service.

Predicts near-term audience behavior changes using rolling window
trend analysis on historical performance data.

Design:
  - Pure function: no DB access
  - Rolling window comparison (recent vs baseline)
  - All signals are explainable
  - No uncontrolled extrapolation
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MIN_VIDEOS       = 8
_WINDOW           = 6
_CONF_THRESHOLD   = 0.55


@dataclass
class AudienceSignal:
    signal_type: str      # retention_drift | fatigue | engagement_shift | hook_sensitivity
    direction: str        # worsening | improving | stable
    magnitude: float      # 0.0–1.0
    confidence: float
    description: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "signal_type": self.signal_type,
            "direction":   self.direction,
            "magnitude":   round(self.magnitude, 3),
            "confidence":  round(self.confidence, 3),
            "description": self.description,
        }


@dataclass
class AudiencePrediction:
    channel_id: str
    platform: str
    signals: List[AudienceSignal] = field(default_factory=list)
    predicted_retention_trend: str = "stable"   # improving | stable | worsening
    predicted_fatigue_level:   str = "low"      # low | moderate | high | critical
    predicted_engagement_regime: str = "stable" # growing | stable | contracting
    overall_risk: str = "low"                   # low | medium | high | critical
    confidence: float = 0.0
    data_quality: str = "insufficient"
    explanation: str = ""

    def significant_signals(self) -> List[AudienceSignal]:
        return [s for s in self.signals if s.confidence >= _CONF_THRESHOLD]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":                  self.channel_id,
            "platform":                    self.platform,
            "signals":                     [s.to_dict() for s in self.signals],
            "significant_signals":         [s.to_dict() for s in self.significant_signals()],
            "predicted_retention_trend":   self.predicted_retention_trend,
            "predicted_fatigue_level":     self.predicted_fatigue_level,
            "predicted_engagement_regime": self.predicted_engagement_regime,
            "overall_risk":                self.overall_risk,
            "confidence":                  round(self.confidence, 3),
            "data_quality":                self.data_quality,
            "explanation":                 self.explanation,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _std(vals: List[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = _mean(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))


def _slope_confidence(baseline: List[float], recent: List[float]) -> tuple[float, float]:
    """Returns (relative_delta, confidence)."""
    b = _mean(baseline)
    r = _mean(recent)
    if b == 0:
        return 0.0, 0.0
    delta = (r - b) / b
    pooled_std = math.sqrt(
        (_std(baseline) ** 2 + _std(recent) ** 2) / 2
    ) if len(baseline) > 1 and len(recent) > 1 else 0.0
    effect = abs(delta) / max(pooled_std / b, 0.01)
    n = len(baseline) + len(recent)
    conf = min(0.90, min(abs(effect) / 3.0, 1.0) * 0.7 + min(n / 20, 1.0) * 0.3)
    return delta, round(conf, 3)


def _direction(delta: float) -> str:
    if delta < -0.05:
        return "worsening"
    if delta > 0.05:
        return "improving"
    return "stable"


def _fatigue_level(completion_delta: float, eng_delta: float) -> str:
    avg_decline = -(completion_delta + eng_delta) / 2
    if avg_decline > 0.20:
        return "critical"
    if avg_decline > 0.10:
        return "high"
    if avg_decline > 0.04:
        return "moderate"
    return "low"


def _overall_risk(signals: List[AudienceSignal]) -> str:
    critical = [s for s in signals if s.direction == "worsening" and s.magnitude > 0.20 and s.confidence >= _CONF_THRESHOLD]
    moderate = [s for s in signals if s.direction == "worsening" and s.magnitude > 0.08 and s.confidence >= _CONF_THRESHOLD]
    if critical:
        return "critical"
    if len(moderate) >= 2:
        return "high"
    if moderate:
        return "medium"
    return "low"


# ── Public API ────────────────────────────────────────────────────────────────

def predict(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    window: int = _WINDOW,
) -> AudiencePrediction:
    """
    Predict near-term audience behavior shifts.
    Performances must be sorted newest-first.
    Returns AudiencePrediction (pure, no DB writes).
    """
    n = len(video_performances)

    if n < _MIN_VIDEOS:
        return AudiencePrediction(
            channel_id=channel_id,
            platform=platform,
            data_quality="insufficient",
            explanation=f"Need at least {_MIN_VIDEOS} videos, have {n}.",
        )

    quality = "low" if n < 12 else ("medium" if n < 25 else "high")
    base_conf = {"low": 0.45, "medium": 0.65, "high": 0.80}.get(quality, 0.50)

    recent   = video_performances[:window]
    baseline = video_performances[window:window * 2] if len(video_performances) >= window * 2 else []

    if not baseline:
        return AudiencePrediction(
            channel_id=channel_id,
            platform=platform,
            data_quality=quality,
            confidence=0.30,
            explanation="Insufficient history to compare windows.",
        )

    def vals(key: str, group: List[Dict]) -> List[float]:
        return [p[key] for p in group if p.get(key) is not None]

    signals: List[AudienceSignal] = []

    # Retention drift
    r_delta, r_conf = _slope_confidence(
        vals("completion_rate", baseline), vals("completion_rate", recent)
    )
    if r_conf > 0:
        signals.append(AudienceSignal(
            signal_type="retention_drift",
            direction=_direction(r_delta),
            magnitude=abs(r_delta),
            confidence=r_conf,
            description=(
                f"Completion rate {_direction(r_delta)} by {abs(r_delta):.1%} "
                f"over last {window} videos (confidence {r_conf:.0%})."
            ),
        ))

    # Engagement shift
    e_delta, e_conf = _slope_confidence(
        vals("engagement_rate", baseline), vals("engagement_rate", recent)
    )
    if e_conf > 0:
        signals.append(AudienceSignal(
            signal_type="engagement_shift",
            direction=_direction(e_delta),
            magnitude=abs(e_delta),
            confidence=e_conf,
            description=(
                f"Engagement rate {_direction(e_delta)} by {abs(e_delta):.1%} "
                f"over last {window} videos (confidence {e_conf:.0%})."
            ),
        ))

    # Hook sensitivity (viral score proxy)
    v_delta, v_conf = _slope_confidence(
        vals("viral_score", baseline), vals("viral_score", recent)
    )
    if v_conf > 0:
        signals.append(AudienceSignal(
            signal_type="hook_sensitivity",
            direction=_direction(v_delta),
            magnitude=abs(v_delta),
            confidence=v_conf,
            description=(
                f"Hook effectiveness (viral score proxy) {_direction(v_delta)} "
                f"by {abs(v_delta):.1%} (confidence {v_conf:.0%})."
            ),
        ))

    # Audience fatigue (combined metric)
    fatigue = _fatigue_level(r_delta, e_delta)
    fatigue_magnitude = max(abs(r_delta), abs(e_delta))
    fatigue_conf = min(r_conf, e_conf) if r_conf and e_conf else max(r_conf, e_conf)
    if fatigue_conf > 0:
        signals.append(AudienceSignal(
            signal_type="fatigue",
            direction="worsening" if fatigue in ("high", "critical") else "stable",
            magnitude=fatigue_magnitude,
            confidence=fatigue_conf,
            description=(
                f"Audience fatigue level: {fatigue}. "
                f"Combined decline in completion and engagement metrics."
            ),
        ))

    pred = AudiencePrediction(
        channel_id=channel_id,
        platform=platform,
        signals=signals,
        predicted_retention_trend=_direction(r_delta),
        predicted_fatigue_level=fatigue,
        predicted_engagement_regime=(
            "growing" if e_delta > 0.05 else ("contracting" if e_delta < -0.05 else "stable")
        ),
        overall_risk=_overall_risk(signals),
        confidence=round(base_conf, 3),
        data_quality=quality,
        explanation=(
            f"Audience analysis based on {n} videos ({quality} quality). "
            f"Retention trend: {_direction(r_delta)}, "
            f"fatigue: {fatigue}, overall risk: {_overall_risk(signals)}."
        ),
    )

    logger.debug(
        "[AudiencePredictor] channel=%s signals=%d risk=%s fatigue=%s",
        channel_id, len(signals), pred.overall_risk, fatigue,
    )
    return pred
