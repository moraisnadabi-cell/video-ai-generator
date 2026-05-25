"""
Video Performance Analyzer.

Correlates structural video attributes (duration, platform) with
performance metrics (completion, engagement, watch time).

Detects:
  • Ideal duration range for the channel
  • Duration efficiency (completion vs video length)
  • Engagement patterns across durations
  • Platform-specific structural recommendations

All functions are pure — no DB access.
Input: list of video+snapshot dicts.
"""
from __future__ import annotations
import logging
import statistics
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Duration buckets (seconds)
_DURATION_BUCKETS: List[Tuple[str, int, int]] = [
    ("ultra_short",  0,   30),
    ("short",        31,  60),
    ("medium",       61,  180),
    ("long",         181, 600),
    ("very_long",    601, 99999),
]

# Platform-specific ideal duration guidelines
_PLATFORM_IDEAL: Dict[str, Tuple[int, int]] = {
    "tiktok":  (15, 90),
    "youtube": (60, 600),
}


# ── Result types ──────────────────────────────────────────────────────────────

@dataclass
class DurationBucketStat:
    bucket:          str
    duration_range:  Tuple[int, int]
    video_count:     int
    avg_completion:  float
    avg_engagement:  float
    avg_views:       float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "bucket":          self.bucket,
            "duration_range":  f"{self.duration_range[0]}–{self.duration_range[1]}s",
            "video_count":     self.video_count,
            "avg_completion":  round(self.avg_completion, 2),
            "avg_engagement":  round(self.avg_engagement, 2),
            "avg_views":       round(self.avg_views, 1),
        }


@dataclass
class PerformanceAnalysis:
    platform:          str
    sample_size:       int
    ideal_duration:    Optional[Tuple[int, int]]   # (min_s, max_s) from data
    platform_ideal:    Tuple[int, int]             # platform guideline
    duration_buckets:  List[DurationBucketStat]
    top_bucket:        Optional[str]               # bucket with best completion
    correlations:      List[Dict[str, Any]]
    insights:          List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "platform":       self.platform,
            "sample_size":    self.sample_size,
            "ideal_duration": (
                f"{self.ideal_duration[0]}–{self.ideal_duration[1]}s"
                if self.ideal_duration else None
            ),
            "platform_ideal": f"{self.platform_ideal[0]}–{self.platform_ideal[1]}s",
            "top_bucket":     self.top_bucket,
            "duration_buckets": [b.to_dict() for b in self.duration_buckets],
            "correlations":   self.correlations,
            "insights":       self.insights,
        }


# ── Core analysis ─────────────────────────────────────────────────────────────

def analyze(
    videos: List[Dict[str, Any]],
    platform: str,
) -> PerformanceAnalysis:
    """
    Analyze performance patterns across a channel's videos.

    videos: list of dicts with keys:
      duration_seconds, completion_rate, engagement_rate, views
    platform: "youtube" | "tiktok"
    """
    platform = platform.lower()
    plat_ideal = _PLATFORM_IDEAL.get(platform, (30, 300))

    if not videos:
        return PerformanceAnalysis(
            platform=platform,
            sample_size=0,
            ideal_duration=None,
            platform_ideal=plat_ideal,
            duration_buckets=[],
            top_bucket=None,
            correlations=[],
            insights=["Insufficient data — no videos to analyze."],
        )

    # ── Duration bucket stats ─────────────────────────────────────────────────
    buckets: List[DurationBucketStat] = []
    for label, lo, hi in _DURATION_BUCKETS:
        group = [
            v for v in videos
            if lo <= (v.get("duration_seconds") or 0) <= hi
        ]
        if not group:
            continue
        buckets.append(DurationBucketStat(
            bucket=label,
            duration_range=(lo, hi),
            video_count=len(group),
            avg_completion=_safe_mean([v.get("completion_rate", 0) for v in group]),
            avg_engagement=_safe_mean([v.get("engagement_rate", 0) for v in group]),
            avg_views=_safe_mean([v.get("views", 0) for v in group]),
        ))

    top_bucket: Optional[str] = None
    if buckets:
        best = max(buckets, key=lambda b: b.avg_completion)
        if best.video_count >= 2:
            top_bucket = best.bucket

    # ── Ideal duration from data ──────────────────────────────────────────────
    ideal_dur: Optional[Tuple[int, int]] = None
    if top_bucket:
        for label, lo, hi in _DURATION_BUCKETS:
            if label == top_bucket:
                ideal_dur = (lo, hi)
                break

    # ── Duration-completion correlation ───────────────────────────────────────
    correlations = _compute_correlations(videos)

    # ── Insights ──────────────────────────────────────────────────────────────
    insights = _build_insights(
        platform=platform,
        buckets=buckets,
        top_bucket=top_bucket,
        ideal_dur=ideal_dur,
        plat_ideal=plat_ideal,
        sample_size=len(videos),
    )

    return PerformanceAnalysis(
        platform=platform,
        sample_size=len(videos),
        ideal_duration=ideal_dur,
        platform_ideal=plat_ideal,
        duration_buckets=buckets,
        top_bucket=top_bucket,
        correlations=correlations,
        insights=insights,
    )


# ── Internal helpers ──────────────────────────────────────────────────────────

def _safe_mean(values: List[float]) -> float:
    v = [x for x in values if x is not None]
    return statistics.mean(v) if v else 0.0


def _compute_correlations(videos: List[Dict]) -> List[Dict[str, Any]]:
    out = []
    # Duration vs completion
    pairs = [
        (v.get("duration_seconds", 0), v.get("completion_rate", 0))
        for v in videos
        if v.get("duration_seconds") and v.get("completion_rate")
    ]
    if len(pairs) >= 3:
        durations    = [p[0] for p in pairs]
        completions  = [p[1] for p in pairs]
        corr = _pearson(durations, completions)
        direction = "negative" if corr < -0.2 else ("positive" if corr > 0.2 else "neutral")
        out.append({
            "type":      "duration_vs_completion",
            "direction": direction,
            "strength":  round(abs(corr), 3),
            "finding":   (
                "Shorter videos achieve higher completion on this channel."
                if direction == "negative" else
                "Longer videos hold completion rate well on this channel."
                if direction == "positive" else
                "Duration does not strongly predict completion rate on this channel."
            ),
        })
    return out


def _pearson(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx  = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy  = sum((y - my) ** 2 for y in ys) ** 0.5
    return num / (dx * dy) if dx * dy else 0.0


def _build_insights(
    platform: str,
    buckets: List[DurationBucketStat],
    top_bucket: Optional[str],
    ideal_dur: Optional[Tuple[int, int]],
    plat_ideal: Tuple[int, int],
    sample_size: int,
) -> List[str]:
    out = []
    if sample_size < 3:
        out.append(f"Only {sample_size} video(s) analyzed — results will improve with more data.")

    if top_bucket and ideal_dur:
        out.append(
            f"Best completion rate on this channel: {top_bucket.replace('_',' ')} videos "
            f"({ideal_dur[0]}–{ideal_dur[1]}s)."
        )
        if not (plat_ideal[0] <= ideal_dur[0] and ideal_dur[1] <= plat_ideal[1]):
            out.append(
                f"Channel performs best outside the typical {platform} range "
                f"({plat_ideal[0]}–{plat_ideal[1]}s) — audience has unique preferences."
            )
    else:
        out.append(
            f"Recommended {platform} duration: {plat_ideal[0]}–{plat_ideal[1]}s "
            f"(platform guideline — not enough data to detect channel-specific ideal)."
        )

    for b in sorted(buckets, key=lambda x: x.avg_completion, reverse=True)[:1]:
        if b.avg_completion > 60:
            out.append(f"{b.bucket.replace('_',' ').title()} videos average {b.avg_completion:.1f}% completion — a strong format for this channel.")

    return out
