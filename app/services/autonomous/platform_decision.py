"""
Platform Decision Engine.

Compares performance across platforms and recommends where to focus.

All functions are pure — no DB access.

Input:
  platform_data: {platform_name: [{viral_score, completion_rate, engagement_rate,
                                    views, published_at}]}
  channel_id: str
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_PLATFORM_BENCHMARKS: Dict[str, Dict[str, float]] = {
    "youtube": {
        "eng_min": 1.0, "eng_target": 4.0,
        "comp_min": 30.0, "comp_target": 55.0,
        "viral_target": 60.0,
    },
    "tiktok": {
        "eng_min": 3.0, "eng_target": 10.0,
        "comp_min": 40.0, "comp_target": 75.0,
        "viral_target": 65.0,
    },
}

_DEFAULT_BENCH: Dict[str, float] = {
    "eng_min": 1.5, "eng_target": 5.0,
    "comp_min": 30.0, "comp_target": 60.0,
    "viral_target": 60.0,
}


@dataclass
class PlatformStats:
    platform:            str
    video_count:         int
    avg_viral_score:     float
    avg_completion_rate: float
    avg_engagement_rate: float
    avg_views:           float
    trend:               str   # growing | stable | declining | insufficient_data

    def to_dict(self) -> Dict[str, Any]:
        return {
            "platform": self.platform,
            "video_count": self.video_count,
            "avg_viral_score": self.avg_viral_score,
            "avg_completion_rate": self.avg_completion_rate,
            "avg_engagement_rate": self.avg_engagement_rate,
            "avg_views": self.avg_views,
            "trend": self.trend,
        }


@dataclass
class PlatformAnalysisResult:
    platforms_analyzed:           List[str]
    strongest_platform:           Optional[str]
    platform_stats:               List[PlatformStats]
    recommendations:              List[str]
    cross_platform_opportunities: List[str]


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


def _compute_stats(platform: str, videos: List[Dict[str, Any]]) -> PlatformStats:
    if not videos:
        return PlatformStats(
            platform=platform, video_count=0,
            avg_viral_score=0.0, avg_completion_rate=0.0,
            avg_engagement_rate=0.0, avg_views=0.0,
            trend="insufficient_data",
        )

    scores = [float(v.get("viral_score", 0)) for v in videos if v.get("viral_score") is not None]
    comps  = [float(v.get("completion_rate", 0)) for v in videos if v.get("completion_rate") is not None]
    engs   = [float(v.get("engagement_rate", 0)) for v in videos if v.get("engagement_rate") is not None]
    views  = [float(v.get("views", 0)) for v in videos if v.get("views") is not None]

    slope = _linear_slope(scores) if len(scores) >= 3 else 0.0
    if slope > 0.3:
        trend = "growing"
    elif slope < -0.3:
        trend = "declining"
    else:
        trend = "stable"

    return PlatformStats(
        platform=platform,
        video_count=len(videos),
        avg_viral_score=round(_safe_mean(scores), 1),
        avg_completion_rate=round(_safe_mean(comps), 1),
        avg_engagement_rate=round(_safe_mean(engs), 2),
        avg_views=round(_safe_mean(views), 0),
        trend=trend,
    )


def _platform_score(stats: PlatformStats) -> float:
    """Composite platform performance score (0–100)."""
    bench = _PLATFORM_BENCHMARKS.get(stats.platform.lower(), _DEFAULT_BENCH)
    viral_norm = min(1.0, stats.avg_viral_score / max(bench["viral_target"], 1)) * 40
    comp_norm  = min(1.0, max(0.0, (stats.avg_completion_rate - bench["comp_min"]) /
                              max(bench["comp_target"] - bench["comp_min"], 1))) * 30
    eng_norm   = min(1.0, max(0.0, (stats.avg_engagement_rate - bench["eng_min"]) /
                              max(bench["eng_target"] - bench["eng_min"], 1))) * 30
    return round(viral_norm + comp_norm + eng_norm, 1)


def analyse(
    platform_data: Dict[str, List[Dict[str, Any]]],
    channel_id: str,
) -> PlatformAnalysisResult:
    if not platform_data:
        return PlatformAnalysisResult(
            platforms_analyzed=[],
            strongest_platform=None,
            platform_stats=[],
            recommendations=["No platform data available."],
            cross_platform_opportunities=[],
        )

    all_stats: List[PlatformStats] = []
    for platform, videos in platform_data.items():
        all_stats.append(_compute_stats(platform, videos))

    platform_scores = {s.platform: _platform_score(s) for s in all_stats}
    strongest = max(platform_scores, key=platform_scores.__getitem__) if platform_scores else None

    recommendations: List[str] = []
    cross_opps: List[str] = []

    # Single-platform channels
    active_platforms = [s for s in all_stats if s.video_count >= 3]
    if len(active_platforms) == 1:
        p = active_platforms[0].platform.lower()
        other = "tiktok" if p == "youtube" else "youtube"
        cross_opps.append(
            f"You're only active on {p}. Repurposing top videos to {other} could expand reach."
        )

    for stats in all_stats:
        bench = _PLATFORM_BENCHMARKS.get(stats.platform.lower(), _DEFAULT_BENCH)
        if stats.video_count < 3:
            recommendations.append(
                f"Post at least 3 more videos on {stats.platform} before drawing conclusions."
            )
            continue

        if stats.trend == "growing":
            recommendations.append(
                f"{stats.platform}: momentum is building — increase posting frequency."
            )
        elif stats.trend == "declining":
            recommendations.append(
                f"{stats.platform}: performance is declining — review hook strategy."
            )

        if stats.avg_engagement_rate < bench["eng_min"]:
            recommendations.append(
                f"{stats.platform}: engagement ({stats.avg_engagement_rate:.2f}%) below minimum. "
                "Add explicit calls-to-action."
            )

    if len(active_platforms) >= 2:
        best = max(active_platforms, key=lambda s: platform_scores[s.platform])
        worst = min(active_platforms, key=lambda s: platform_scores[s.platform])
        cross_opps.append(
            f"Best format from {best.platform} (score {platform_scores[best.platform]:.0f}) "
            f"may transfer well to {worst.platform} — try it there."
        )

    logger.info(
        "[PlatformDecision] channel=%s platforms=%s strongest=%s",
        channel_id, list(platform_data.keys()), strongest,
    )

    return PlatformAnalysisResult(
        platforms_analyzed=list(platform_data.keys()),
        strongest_platform=strongest,
        platform_stats=all_stats,
        recommendations=recommendations,
        cross_platform_opportunities=cross_opps,
    )
