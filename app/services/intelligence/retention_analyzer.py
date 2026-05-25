"""
Retention Intelligence Analyzer.

Analyzes audience retention curves to detect:
  • Drop points (where viewers abandon)
  • Hook effectiveness (first 5–15 seconds)
  • Mid-video stability
  • Completion zones
  • Retention slope (overall trend)

All functions are pure — no DB access.
Input: List[{timestamp_second, retention_percentage}]
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Thresholds
_DROP_THRESHOLD     = 4.0    # % drop in one step to flag as drop point
_CRITICAL_DROP      = 10.0   # % drop — flagged as critical
_HOOK_WINDOW        = 15     # seconds — "hook zone"
_EARLY_WINDOW       = 30     # seconds — "early retention"
_STABILITY_WINDOW   = (0.30, 0.70)  # 30%–70% of video — "mid-video zone"


# ── Result types ──────────────────────────────────────────────────────────────

@dataclass
class DropPoint:
    timestamp_second:  int
    retention_before:  float
    retention_after:   float
    drop_magnitude:    float
    severity:          str       # warning | critical
    label:             str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp_second": self.timestamp_second,
            "retention_before": round(self.retention_before, 2),
            "retention_after":  round(self.retention_after, 2),
            "drop_magnitude":   round(self.drop_magnitude, 2),
            "severity":         self.severity,
            "label":            self.label,
        }


@dataclass
class RetentionAnalysis:
    # Retention at key windows
    hook_retention:   float   # % still watching at end of hook window
    early_retention:  float   # % still watching at 30s
    mid_retention:    float   # average retention in mid-video zone
    completion_rate:  float   # % watching to last data point

    # Curve behavior
    slope:            float   # overall change per second (negative = declining)
    avg_drop_rate:    float   # average drop per data point
    drop_points:      List[DropPoint] = field(default_factory=list)

    # Classification
    classification:   str = "unknown"
    # strong_hook | weak_hook | cliff_drop | steady_decline | mid_cliff | stable | late_cta_exit

    # Human-readable insights
    insights:         List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hook_retention":  round(self.hook_retention, 2),
            "early_retention": round(self.early_retention, 2),
            "mid_retention":   round(self.mid_retention, 2),
            "completion_rate": round(self.completion_rate, 2),
            "slope":           round(self.slope, 4),
            "avg_drop_rate":   round(self.avg_drop_rate, 4),
            "drop_points":     [dp.to_dict() for dp in self.drop_points],
            "classification":  self.classification,
            "insights":        self.insights,
        }


# ── Core analysis ─────────────────────────────────────────────────────────────

def analyze(
    curve: List[Dict[str, Any]],
    video_duration: Optional[int] = None,
) -> RetentionAnalysis:
    """
    Full retention analysis from a retention curve.

    curve: list of {timestamp_second, retention_percentage} dicts,
           sorted ascending by timestamp_second.
    video_duration: total video length in seconds (for mid-video zone calc).
    """
    if not curve:
        return RetentionAnalysis(
            hook_retention=0, early_retention=0, mid_retention=0,
            completion_rate=0, slope=0, avg_drop_rate=0,
            classification="no_data",
            insights=["No retention data available for this video."],
        )

    # Sort by second
    curve = sorted(curve, key=lambda p: p.get("timestamp_second", 0))
    retentions = [p["retention_percentage"] for p in curve]
    seconds    = [p["timestamp_second"]     for p in curve]

    start_ret  = retentions[0] if retentions else 100.0
    end_ret    = retentions[-1] if retentions else 0.0
    max_second = seconds[-1] if seconds else 1
    duration   = video_duration or max_second or 1

    # ── Key window values ─────────────────────────────────────────────────────
    hook_ret  = _retention_at(curve, _HOOK_WINDOW)
    early_ret = _retention_at(curve, _EARLY_WINDOW)
    mid_ret   = _avg_retention_range(curve, duration * _STABILITY_WINDOW[0], duration * _STABILITY_WINDOW[1])
    comp_rate = end_ret

    # ── Slope (overall trend per second) ──────────────────────────────────────
    total_seconds = max(max_second - seconds[0], 1)
    slope = (end_ret - start_ret) / total_seconds

    # ── Drop rate ─────────────────────────────────────────────────────────────
    drops = [
        max(0.0, retentions[i - 1] - retentions[i])
        for i in range(1, len(retentions))
    ]
    avg_drop = sum(drops) / len(drops) if drops else 0.0

    # ── Drop points ───────────────────────────────────────────────────────────
    drop_points = _find_drop_points(curve)

    # ── Classification ────────────────────────────────────────────────────────
    hook_loss  = start_ret - hook_ret
    early_loss = start_ret - early_ret
    late_loss  = mid_ret   - comp_rate

    if hook_loss > 20:
        classification = "weak_hook"
    elif hook_loss < 5 and early_loss < 10:
        classification = "strong_hook"
    elif any(dp.drop_magnitude > 15 for dp in drop_points):
        classification = "cliff_drop"
    elif late_loss > 20:
        classification = "late_cta_exit"
    elif avg_drop < 0.8:
        classification = "stable"
    else:
        classification = "steady_decline"

    # ── Insights ──────────────────────────────────────────────────────────────
    insights = _build_insights(
        hook_ret=hook_ret,
        hook_loss=hook_loss,
        early_ret=early_ret,
        mid_ret=mid_ret,
        comp_rate=comp_rate,
        drop_points=drop_points,
        avg_drop=avg_drop,
        classification=classification,
    )

    logger.debug(
        "[RetentionAnalyzer] class=%s hook=%.1f%% early=%.1f%% comp=%.1f%% drops=%d",
        classification, hook_ret, early_ret, comp_rate, len(drop_points),
    )

    return RetentionAnalysis(
        hook_retention=hook_ret,
        early_retention=early_ret,
        mid_retention=mid_ret,
        completion_rate=comp_rate,
        slope=slope,
        avg_drop_rate=avg_drop,
        drop_points=drop_points,
        classification=classification,
        insights=insights,
    )


# ── Internal helpers ──────────────────────────────────────────────────────────

def _retention_at(curve: List[Dict], target_second: float) -> float:
    """Interpolated retention at a specific second."""
    for i, point in enumerate(curve):
        if point["timestamp_second"] >= target_second:
            if i == 0:
                return point["retention_percentage"]
            prev = curve[i - 1]
            # Linear interpolation
            span = point["timestamp_second"] - prev["timestamp_second"]
            if span == 0:
                return point["retention_percentage"]
            t = (target_second - prev["timestamp_second"]) / span
            return prev["retention_percentage"] + t * (
                point["retention_percentage"] - prev["retention_percentage"]
            )
    return curve[-1]["retention_percentage"] if curve else 0.0


def _avg_retention_range(curve: List[Dict], start_s: float, end_s: float) -> float:
    in_range = [
        p["retention_percentage"]
        for p in curve
        if start_s <= p["timestamp_second"] <= end_s
    ]
    return sum(in_range) / len(in_range) if in_range else 0.0


def _find_drop_points(curve: List[Dict]) -> List[DropPoint]:
    points = []
    for i in range(1, len(curve)):
        prev = curve[i - 1]
        curr = curve[i]
        drop = prev["retention_percentage"] - curr["retention_percentage"]
        if drop >= _DROP_THRESHOLD:
            severity = "critical" if drop >= _CRITICAL_DROP else "warning"
            label = (
                f"Drop of {drop:.1f}% at {curr['timestamp_second']}s — "
                f"{'critical viewer exit' if severity == 'critical' else 'audience thinning'}"
            )
            points.append(DropPoint(
                timestamp_second=curr["timestamp_second"],
                retention_before=prev["retention_percentage"],
                retention_after=curr["retention_percentage"],
                drop_magnitude=round(drop, 2),
                severity=severity,
                label=label,
            ))
    return points


def _build_insights(
    hook_ret: float,
    hook_loss: float,
    early_ret: float,
    mid_ret: float,
    comp_rate: float,
    drop_points: List[DropPoint],
    avg_drop: float,
    classification: str,
) -> List[str]:
    out: List[str] = []

    if hook_loss < 5:
        out.append(f"Strong hook — only {hook_loss:.1f}% audience lost in first {_HOOK_WINDOW}s.")
    elif hook_loss > 20:
        out.append(f"Weak hook — {hook_loss:.1f}% audience lost in first {_HOOK_WINDOW}s. Intro needs immediate value delivery.")
    else:
        out.append(f"Average hook — {hook_loss:.1f}% drop in first {_HOOK_WINDOW}s.")

    if early_ret > 70:
        out.append("Excellent early retention — content hooks viewers through the opening.")
    elif early_ret < 40:
        out.append("Low early retention — viewers losing interest before 30s mark.")

    critical = [dp for dp in drop_points if dp.severity == "critical"]
    if critical:
        positions = ", ".join(f"{dp.timestamp_second}s" for dp in critical[:3])
        out.append(f"Critical drop(s) detected at: {positions}. Investigate pacing or content transitions.")
    elif drop_points:
        out.append(f"{len(drop_points)} minor drop point(s) — acceptable for natural viewing behavior.")
    else:
        out.append("No significant drop points — audience retained consistently throughout.")

    if comp_rate > 60:
        out.append(f"High completion rate ({comp_rate:.1f}%) — content holds value to the end.")
    elif comp_rate < 30:
        out.append(f"Low completion rate ({comp_rate:.1f}%) — outro or CTA placement may be too late.")

    if avg_drop < 0.5:
        out.append("Audience stability is excellent — very gradual decline throughout.")

    return out
