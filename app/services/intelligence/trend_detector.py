"""
Trend Detection Engine.

Detects performance trends over time from historical analytics snapshots.

Analyzes:
  • Channel-level growth/decline in views, engagement, completion
  • Per-metric trend slope via linear regression
  • Trend classification: growing | declining | stable | volatile | recovering

All functions are pure — no DB access.
Input: list of {collected_at (datetime), views, engagement_rate, completion_rate, ...}
"""
from __future__ import annotations
import logging
import statistics
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Minimum snapshots required for a meaningful trend
_MIN_SNAPSHOTS = 3

# Slope thresholds for classification (per day)
_GROWING_THRESHOLD  =  0.5    # positive slope > 0.5 units/day
_DECLINING_THRESHOLD = -0.5
_VOLATILE_CV        =  0.40   # coefficient of variation above this = volatile


# ── Result types ──────────────────────────────────────────────────────────────

@dataclass
class MetricTrend:
    metric:         str
    slope:          float    # change per day
    direction:      str      # growing | declining | stable
    first_value:    float
    last_value:     float
    change_pct:     float    # total percentage change
    r_squared:      float    # 0–1; how well slope fits data
    confidence:     float    # 0–1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric":      self.metric,
            "slope":       round(self.slope, 4),
            "direction":   self.direction,
            "first_value": round(self.first_value, 2),
            "last_value":  round(self.last_value, 2),
            "change_pct":  round(self.change_pct, 2),
            "r_squared":   round(self.r_squared, 3),
            "confidence":  round(self.confidence, 3),
        }


@dataclass
class ChannelTrend:
    channel_id:     str
    platform:       str
    snapshot_count: int
    time_span_days: float
    overall:        str      # growing | declining | stable | volatile | recovering
    metric_trends:  List[MetricTrend] = field(default_factory=list)
    insights:       List[str]         = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":     self.channel_id,
            "platform":       self.platform,
            "snapshot_count": self.snapshot_count,
            "time_span_days": round(self.time_span_days, 1),
            "overall":        self.overall,
            "metric_trends":  [t.to_dict() for t in self.metric_trends],
            "insights":       self.insights,
        }


# ── Core analysis ─────────────────────────────────────────────────────────────

def analyze_channel(
    channel_id: str,
    platform: str,
    snapshots: List[Dict[str, Any]],
) -> ChannelTrend:
    """
    Detect growth/decline trends for a channel from its snapshot history.

    snapshots: list of dicts with collected_at (datetime) and metrics.
               Must be sorted ascending by collected_at.
    """
    if len(snapshots) < _MIN_SNAPSHOTS:
        return ChannelTrend(
            channel_id=channel_id,
            platform=platform,
            snapshot_count=len(snapshots),
            time_span_days=0,
            overall="insufficient_data",
            insights=[
                f"Only {len(snapshots)} snapshot(s) available. "
                f"At least {_MIN_SNAPSHOTS} needed for reliable trend detection."
            ],
        )

    snaps = sorted(snapshots, key=lambda s: s["collected_at"])
    t0: datetime = snaps[0]["collected_at"]
    t1: datetime = snaps[-1]["collected_at"]
    span_days = max((t1 - t0).total_seconds() / 86400, 0.01)

    # Time axis in days from first snapshot
    days = [(s["collected_at"] - t0).total_seconds() / 86400 for s in snaps]

    metric_trends = []
    for metric in ("views", "engagement_rate", "completion_rate", "ctr"):
        values = [float(s.get(metric) or 0) for s in snaps]
        if all(v == 0 for v in values):
            continue
        trend = _compute_metric_trend(metric, days, values)
        metric_trends.append(trend)

    # Overall classification
    directions = [t.direction for t in metric_trends]
    growing_count  = directions.count("growing")
    declining_count = directions.count("declining")

    # Check for volatility
    view_values = [float(s.get("views") or 0) for s in snaps]
    is_volatile = _coefficient_of_variation(view_values) > _VOLATILE_CV

    if is_volatile and span_days < 14:
        overall = "volatile"
    elif growing_count > declining_count:
        overall = "growing"
    elif declining_count > growing_count:
        # Recovery check: last 3 snapshots improving despite overall decline
        if len(snaps) >= 5:
            recent = [float(s.get("views") or 0) for s in snaps[-3:]]
            earlier = [float(s.get("views") or 0) for s in snaps[-6:-3]]
            if _safe_mean(recent) > _safe_mean(earlier) * 1.05:
                overall = "recovering"
            else:
                overall = "declining"
        else:
            overall = "declining"
    else:
        overall = "stable"

    insights = _build_insights(
        overall=overall,
        metric_trends=metric_trends,
        span_days=span_days,
        snapshot_count=len(snaps),
    )

    logger.debug(
        "[TrendDetector] channel=%s overall=%s span=%.1fd snapshots=%d",
        channel_id, overall, span_days, len(snaps),
    )

    return ChannelTrend(
        channel_id=channel_id,
        platform=platform,
        snapshot_count=len(snaps),
        time_span_days=span_days,
        overall=overall,
        metric_trends=metric_trends,
        insights=insights,
    )


# ── Internal helpers ──────────────────────────────────────────────────────────

def _compute_metric_trend(
    metric: str,
    days: List[float],
    values: List[float],
) -> MetricTrend:
    slope, intercept, r2 = _linear_regression(days, values)

    # Normalize slope to "per day"
    span = max(days[-1] - days[0], 1)
    direction = (
        "growing"   if slope >  _GROWING_THRESHOLD  else
        "declining" if slope <  _DECLINING_THRESHOLD else
        "stable"
    )

    first_val = values[0]
    last_val  = values[-1]
    change_pct = ((last_val - first_val) / first_val * 100) if first_val else 0.0
    confidence = min(r2 * (len(values) / 10), 1.0)  # scale by sample size

    return MetricTrend(
        metric=metric,
        slope=round(slope, 4),
        direction=direction,
        first_value=first_val,
        last_value=last_val,
        change_pct=round(change_pct, 2),
        r_squared=round(r2, 3),
        confidence=round(confidence, 3),
    )


def _linear_regression(xs: List[float], ys: List[float]):
    """Returns (slope, intercept, r_squared)."""
    n = len(xs)
    if n < 2:
        return 0.0, 0.0, 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    slope = num / den if den else 0.0
    intercept = my - slope * mx
    # R²
    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - my) ** 2 for y in ys)
    r2 = 1.0 - ss_res / ss_tot if ss_tot else 0.0
    return slope, intercept, max(0.0, r2)


def _coefficient_of_variation(values: List[float]) -> float:
    vals = [v for v in values if v > 0]
    if len(vals) < 2:
        return 0.0
    mean = statistics.mean(vals)
    std  = statistics.stdev(vals)
    return std / mean if mean else 0.0


def _safe_mean(values: List[float]) -> float:
    v = [x for x in values if x is not None]
    return sum(v) / len(v) if v else 0.0


def _build_insights(
    overall: str,
    metric_trends: List[MetricTrend],
    span_days: float,
    snapshot_count: int,
) -> List[str]:
    out = []

    labels = {
        "growing":           "Channel is on a positive growth trajectory.",
        "declining":         "Channel performance is declining — content or posting strategy may need adjustment.",
        "stable":            "Channel performance is stable with no strong trend in either direction.",
        "volatile":          "Channel metrics are volatile — performance varies widely between videos.",
        "recovering":        "Channel showed earlier decline but recent metrics are improving.",
        "insufficient_data": "Not enough data for reliable trend analysis.",
    }
    out.append(labels.get(overall, "Trend analysis complete."))

    for t in metric_trends:
        if t.direction == "growing" and abs(t.change_pct) > 20:
            out.append(
                f"{t.metric.replace('_',' ').title()} grew {t.change_pct:.1f}% "
                f"over {span_days:.0f} days."
            )
        elif t.direction == "declining" and abs(t.change_pct) > 20:
            out.append(
                f"{t.metric.replace('_',' ').title()} declined {abs(t.change_pct):.1f}% "
                f"over {span_days:.0f} days — warrants attention."
            )

    if span_days < 7:
        out.append("Trend window is under 7 days — conclusions will become more reliable with more history.")

    return out
