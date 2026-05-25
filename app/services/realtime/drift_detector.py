"""
Drift Detector — pure service.

Compares rolling window performance vs baseline to detect statistically
significant drift in key metrics.

Design:
  - Pure function: no DB writes (caller persists DriftSignal rows)
  - Rolling window: last N videos vs baseline N videos before that
  - Confidence scoring: based on effect size + sample size
  - Confidence threshold: 0.60 minimum before considering drift real
  - magnitude: −1.0 (severe decline) → +1.0 (strong improvement)
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_CONFIDENCE_THRESHOLD = 0.60
_DEFAULT_WINDOW = 10  # videos in each window


@dataclass
class DriftResult:
    drift_type: str
    magnitude: float        # −1 to +1
    confidence: float       # 0.0 to 1.0
    description: str
    window_size: int
    is_significant: bool    # confidence >= threshold
    baseline_mean: float
    recent_mean: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "drift_type":    self.drift_type,
            "magnitude":     round(self.magnitude, 3),
            "confidence":    round(self.confidence, 3),
            "description":   self.description,
            "window_size":   self.window_size,
            "is_significant": self.is_significant,
            "baseline_mean": round(self.baseline_mean, 4),
            "recent_mean":   round(self.recent_mean, 4),
        }


@dataclass
class DriftDetectionResult:
    channel_id: str
    platform: str
    signals: List[DriftResult] = field(default_factory=list)
    overall_severity: str = "none"   # none | mild | moderate | severe

    def significant_signals(self) -> List[DriftResult]:
        return [s for s in self.signals if s.is_significant]


# ── Core maths ────────────────────────────────────────────────────────────────

def _mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _std(values: List[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = _mean(values)
    variance = sum((x - m) ** 2 for x in values) / (len(values) - 1)
    return math.sqrt(variance)


def _cohen_d(group1: List[float], group2: List[float]) -> float:
    """Cohen's d effect size between two groups."""
    if not group1 or not group2:
        return 0.0
    pooled_std = math.sqrt(
        ((_std(group1) ** 2) * (len(group1) - 1) + (_std(group2) ** 2) * (len(group2) - 1))
        / max(len(group1) + len(group2) - 2, 1)
    )
    if pooled_std == 0:
        return 0.0
    return (_mean(group2) - _mean(group1)) / pooled_std


def _effect_to_confidence(d: float, n: int) -> float:
    """
    Heuristic confidence from effect size (Cohen's d) and sample size.
    Returns 0.0–1.0.
    """
    if n < 4:
        return 0.0
    # Clamp effect size contribution
    effect_contrib = min(abs(d) / 2.0, 1.0)
    # Sample size contribution: grows log-linearly from n=4 to n=30+
    size_contrib = min(math.log(n - 3, 10) / math.log(27, 10), 1.0)
    return round(effect_contrib * 0.7 + size_contrib * 0.3, 3)


def _magnitude(baseline: float, recent: float) -> float:
    """Signed magnitude: positive = improvement, negative = decline. Clamped −1 to +1."""
    if baseline == 0:
        return 0.0
    delta = (recent - baseline) / baseline
    return max(-1.0, min(1.0, round(delta, 3)))


# ── Per-metric detectors ──────────────────────────────────────────────────────

def _detect_metric(
    performances: List[Dict[str, Any]],
    metric_key: str,
    drift_type: str,
    window: int,
) -> Optional[DriftResult]:
    values = [
        p[metric_key] for p in performances
        if p.get(metric_key) is not None
    ]
    if len(values) < window * 2:
        return None

    baseline = values[window:][:window]   # older window
    recent   = values[:window]             # newest window

    d       = _cohen_d(baseline, recent)
    conf    = _effect_to_confidence(d, window)
    bm      = _mean(baseline)
    rm      = _mean(recent)
    mag     = _magnitude(bm, rm)

    direction = "improved" if mag > 0 else "declined"
    pct_change = abs(mag) * 100

    description = (
        f"{drift_type.replace('_', ' ').title()} {direction} "
        f"{pct_change:.1f}% over last {window} videos "
        f"(baseline {bm:.3f} → recent {rm:.3f}, confidence {conf:.2f})."
    )

    return DriftResult(
        drift_type=drift_type,
        magnitude=mag,
        confidence=conf,
        description=description,
        window_size=window,
        is_significant=conf >= _CONFIDENCE_THRESHOLD,
        baseline_mean=bm,
        recent_mean=rm,
    )


def _detect_hook_performance(
    performances: List[Dict[str, Any]],
    window: int,
) -> Optional[DriftResult]:
    """
    Hook performance drift: viral_score proxy for hook quality.
    """
    return _detect_metric(performances, "viral_score", "hook_performance", window)


def _detect_pacing_drift(
    performances: List[Dict[str, Any]],
    window: int,
) -> Optional[DriftResult]:
    """
    Pacing drift: represented by duration_seconds change vs completion rate.
    Proxy: completion_rate per second of content.
    """
    enriched = []
    for p in performances:
        dur = p.get("duration_seconds")
        comp = p.get("completion_rate")
        if dur and comp and dur > 0:
            enriched.append({**p, "comp_per_second": comp / dur})

    return _detect_metric(enriched, "comp_per_second", "pacing", window)


# ── Public API ────────────────────────────────────────────────────────────────

def detect(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    window: int = _DEFAULT_WINDOW,
) -> DriftDetectionResult:
    """
    Run all drift detectors against the video performance history.
    Performances must be sorted newest-first.
    Returns DriftDetectionResult (pure, no DB writes).
    """
    result = DriftDetectionResult(channel_id=channel_id, platform=platform)

    detectors = [
        ("completion_rate",  "completion"),
        ("engagement_rate",  "engagement"),
        ("viral_score",      "viral_score"),
    ]

    for metric_key, drift_type in detectors:
        signal = _detect_metric(video_performances, metric_key, drift_type, window)
        if signal:
            result.signals.append(signal)

    # Hook performance uses viral_score but with a different label
    hook_signal = _detect_hook_performance(video_performances, window)
    if hook_signal:
        hook_signal.drift_type = "hook_performance"
        result.signals.append(hook_signal)

    pacing_signal = _detect_pacing_drift(video_performances, window)
    if pacing_signal:
        result.signals.append(pacing_signal)

    # Deduplicate (viral_score may appear twice — keep most confident)
    seen: Dict[str, DriftResult] = {}
    for s in result.signals:
        if s.drift_type not in seen or s.confidence > seen[s.drift_type].confidence:
            seen[s.drift_type] = s
    result.signals = list(seen.values())

    # Overall severity
    significant = result.significant_signals()
    critical_declines = [s for s in significant if s.magnitude < -0.30]
    moderate_declines = [s for s in significant if -0.30 <= s.magnitude < -0.10]

    if critical_declines:
        result.overall_severity = "severe"
    elif len(moderate_declines) >= 2:
        result.overall_severity = "moderate"
    elif significant:
        result.overall_severity = "mild"
    else:
        result.overall_severity = "none"

    logger.debug(
        "[DriftDetector] channel=%s signals=%d significant=%d severity=%s",
        channel_id, len(result.signals), len(significant), result.overall_severity,
    )
    return result
