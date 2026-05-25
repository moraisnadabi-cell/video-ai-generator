"""
Saturation Predictor — pure service.

Detects hook/strategy overuse and estimates audience desensitization
by comparing performance across video clusters and repetition patterns.

Design:
  - Pure function: no DB access
  - Historical comparison across hook types
  - Platform-aware thresholds
  - Confidence-gated signals only
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MIN_VIDEOS      = 6
_CONF_THRESHOLD  = 0.55

# Platform-specific saturation thresholds (lower = audience fatigues faster)
_PLATFORM_TOLERANCE: Dict[str, float] = {
    "youtube":  0.65,   # longer audience patience
    "tiktok":   0.45,   # very low tolerance for repetition
    "instagram": 0.55,
    "default":   0.55,
}


@dataclass
class SaturationSignal:
    signal_type: str      # hook_saturation | structure_repetition | cta_overuse | pacing_fatigue
    severity: str         # low | moderate | high | critical
    confidence: float
    affected_metric: str
    description: str
    recommended_action: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "signal_type":        self.signal_type,
            "severity":           self.severity,
            "confidence":         round(self.confidence, 3),
            "affected_metric":    self.affected_metric,
            "description":        self.description,
            "recommended_action": self.recommended_action,
        }


@dataclass
class SaturationReport:
    channel_id: str
    platform: str
    signals: List[SaturationSignal] = field(default_factory=list)
    overall_saturation_level: str = "none"  # none | low | moderate | high | critical
    platform_tolerance: float = 0.55
    confidence: float = 0.0
    data_quality: str = "insufficient"
    hook_diversity_score: float = 0.0   # 0–1: 1 = fully diverse, 0 = single hook
    rotation_recommended: bool = False
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":               self.channel_id,
            "platform":                 self.platform,
            "signals":                  [s.to_dict() for s in self.signals],
            "overall_saturation_level": self.overall_saturation_level,
            "platform_tolerance":       round(self.platform_tolerance, 2),
            "confidence":               round(self.confidence, 3),
            "data_quality":             self.data_quality,
            "hook_diversity_score":     round(self.hook_diversity_score, 3),
            "rotation_recommended":     self.rotation_recommended,
            "explanation":              self.explanation,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _std(vals: List[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = _mean(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))


def _severity(magnitude: float) -> str:
    if magnitude > 0.30:
        return "critical"
    if magnitude > 0.18:
        return "high"
    if magnitude > 0.08:
        return "moderate"
    return "low"


def _hook_diversity(performances: List[Dict[str, Any]]) -> float:
    """
    Estimate hook diversity from hook_type field.
    Falls back to 0.5 if metadata is absent.
    """
    hook_types = [p.get("hook_type") for p in performances if p.get("hook_type")]
    if not hook_types:
        return 0.5  # unknown = assume moderate diversity
    unique = len(set(hook_types))
    total  = len(hook_types)
    return round(unique / total, 3)


def _declining_slope(values: List[float]) -> float:
    """
    Computes trailing decline: compares last quarter to first quarter.
    Returns negative value if declining, positive if improving.
    """
    n = len(values)
    if n < 4:
        return 0.0
    quarter = max(2, n // 4)
    first   = _mean(values[:quarter])
    last    = _mean(values[-quarter:])
    if first == 0:
        return 0.0
    return (last - first) / first


# ── Public API ────────────────────────────────────────────────────────────────

def predict(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
) -> SaturationReport:
    """
    Detect saturation and strategy overuse patterns.
    Performances sorted newest-first.
    Returns SaturationReport (pure, no DB writes).
    """
    n = len(video_performances)
    platform_key = platform.lower() if platform else "default"
    tolerance = _PLATFORM_TOLERANCE.get(platform_key, _PLATFORM_TOLERANCE["default"])

    if n < _MIN_VIDEOS:
        return SaturationReport(
            channel_id=channel_id,
            platform=platform,
            platform_tolerance=tolerance,
            data_quality="insufficient",
            explanation=f"Need at least {_MIN_VIDEOS} videos, have {n}.",
        )

    quality = "low" if n < 10 else ("medium" if n < 20 else "high")
    base_conf = {"low": 0.45, "medium": 0.62, "high": 0.80}.get(quality, 0.50)

    # Reverse for chronological order for slope analysis
    chrono = list(reversed(video_performances))

    def vals(key: str) -> List[float]:
        return [p[key] for p in chrono if p.get(key) is not None]

    signals: List[SaturationSignal] = []

    # Hook diversity
    diversity = _hook_diversity(video_performances)

    # Completion rate saturation
    comp_vals = vals("completion_rate")
    comp_slope = _declining_slope(comp_vals) if comp_vals else 0.0
    if comp_slope < -0.08 and len(comp_vals) >= _MIN_VIDEOS:
        mag = abs(comp_slope)
        conf = min(base_conf, 0.5 + mag)
        signals.append(SaturationSignal(
            signal_type="hook_saturation",
            severity=_severity(mag),
            confidence=conf,
            affected_metric="completion_rate",
            description=(
                f"Completion rate declined {mag:.1%} from early to recent videos, "
                f"suggesting hook/format saturation."
            ),
            recommended_action="Rotate hook style or introduce structural novelty.",
        ))

    # Engagement saturation
    eng_vals = vals("engagement_rate")
    eng_slope = _declining_slope(eng_vals) if eng_vals else 0.0
    if eng_slope < -0.10 and len(eng_vals) >= _MIN_VIDEOS:
        mag = abs(eng_slope)
        conf = min(base_conf, 0.5 + mag)
        signals.append(SaturationSignal(
            signal_type="cta_overuse",
            severity=_severity(mag),
            confidence=conf,
            affected_metric="engagement_rate",
            description=(
                f"Engagement rate declined {mag:.1%} over time. "
                f"CTA fatigue or structural repetition likely."
            ),
            recommended_action="Experiment with CTA placement variation or new CTA formats.",
        ))

    # Viral score saturation
    vir_vals = vals("viral_score")
    vir_slope = _declining_slope(vir_vals) if vir_vals else 0.0
    if vir_slope < -0.12 and len(vir_vals) >= _MIN_VIDEOS:
        mag = abs(vir_slope)
        conf = min(base_conf, 0.5 + mag * 0.8)
        signals.append(SaturationSignal(
            signal_type="structure_repetition",
            severity=_severity(mag),
            confidence=conf,
            affected_metric="viral_score",
            description=(
                f"Viral potential declined {mag:.1%}. "
                f"Content structure may be over-repeated."
            ),
            recommended_action="Introduce new content format or pacing pattern.",
        ))

    # Hook diversity saturation
    if diversity < tolerance:
        diversity_deficit = tolerance - diversity
        severity = _severity(diversity_deficit)
        signals.append(SaturationSignal(
            signal_type="hook_saturation",
            severity=severity,
            confidence=min(base_conf, 0.5 + diversity_deficit),
            affected_metric="hook_diversity",
            description=(
                f"Hook diversity score {diversity:.0%} is below platform tolerance "
                f"{tolerance:.0%} for {platform}. "
                f"Audience is likely seeing repetitive entry patterns."
            ),
            recommended_action=(
                f"Increase hook variety. Platform tolerance requires "
                f">={tolerance:.0%} diversity."
            ),
        ))

    # Overall saturation level
    critical = [s for s in signals if s.severity == "critical" and s.confidence >= _CONF_THRESHOLD]
    high     = [s for s in signals if s.severity == "high"     and s.confidence >= _CONF_THRESHOLD]
    moderate = [s for s in signals if s.severity == "moderate" and s.confidence >= _CONF_THRESHOLD]

    if critical:
        overall = "critical"
    elif len(high) >= 2 or (high and moderate):
        overall = "high"
    elif high or len(moderate) >= 2:
        overall = "moderate"
    elif moderate:
        overall = "low"
    else:
        overall = "none"

    rotation_recommended = overall in ("moderate", "high", "critical")

    report = SaturationReport(
        channel_id=channel_id,
        platform=platform,
        signals=signals,
        overall_saturation_level=overall,
        platform_tolerance=tolerance,
        confidence=round(base_conf, 3),
        data_quality=quality,
        hook_diversity_score=diversity,
        rotation_recommended=rotation_recommended,
        explanation=(
            f"Saturation analysis for {n} videos on {platform} "
            f"({quality} quality). Level: {overall}. "
            f"Hook diversity: {diversity:.0%} "
            f"({'below' if diversity < tolerance else 'at/above'} platform threshold). "
            + ("Content rotation is recommended." if rotation_recommended else
               "No immediate rotation needed.")
        ),
    )

    logger.debug(
        "[SaturationPredictor] channel=%s level=%s diversity=%.2f signals=%d",
        channel_id, overall, diversity, len(signals),
    )
    return report
