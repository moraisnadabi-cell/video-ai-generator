"""
Duration & Pacing Advisor.

Analyses video duration patterns against completion rate to recommend
the ideal duration range and pacing improvements for a channel.

All functions are pure — no DB access.

Input:  list of video dicts with duration_seconds, completion_rate, engagement_rate, views
Output: DurationAdviceResult with bucket analysis and Recommendation objects.
"""
from __future__ import annotations
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.services.intelligence.performance_analyzer import (
    analyze as perf_analyse,
    _DURATION_BUCKETS,
    _PLATFORM_IDEAL,
)
from app.services.recommendation.recommendation_engine import Recommendation

logger = logging.getLogger(__name__)


@dataclass
class DurationAdviceResult:
    current_avg_duration: float
    ideal_range:          Optional[str]
    platform_ideal:       str
    top_bucket:           Optional[str]
    recommendations:      List[Recommendation]
    bucket_stats:         List[Dict[str, Any]]
    insights:             List[str]


# ── Core analysis ─────────────────────────────────────────────────────────────

def advise(
    videos: List[Dict[str, Any]],
    platform: str,
    channel_id: str,
) -> DurationAdviceResult:
    """
    Generate duration and pacing recommendations for a channel.

    videos: list of dicts with duration_seconds, completion_rate, engagement_rate, views
    """
    p = platform.lower()
    recs: List[Recommendation] = []
    insights: List[str] = []

    plat_ideal = _PLATFORM_IDEAL.get(p, (30, 300))
    plat_ideal_str = f"{plat_ideal[0]}–{plat_ideal[1]}s"

    if not videos:
        return DurationAdviceResult(
            current_avg_duration=0.0,
            ideal_range=None,
            platform_ideal=plat_ideal_str,
            top_bucket=None,
            recommendations=[],
            bucket_stats=[],
            insights=["No video data available for duration analysis."],
        )

    durations = [v.get("duration_seconds") or 0 for v in videos]
    valid_durations = [d for d in durations if d > 0]
    avg_duration = sum(valid_durations) / len(valid_durations) if valid_durations else 0.0

    # Run performance analyzer for bucket stats
    perf = perf_analyse(videos, p)
    bucket_stats = [b.to_dict() for b in perf.duration_buckets]

    ideal_range_str: Optional[str] = None
    if perf.ideal_duration:
        ideal_range_str = f"{perf.ideal_duration[0]}–{perf.ideal_duration[1]}s"

    # ── Recommendations ───────────────────────────────────────────────────────

    # 1. Top-performing bucket recommendation
    if perf.top_bucket and perf.ideal_duration:
        bucket_lo, bucket_hi = perf.ideal_duration
        if not (bucket_lo <= avg_duration <= bucket_hi):
            direction = "shorter" if avg_duration > bucket_hi else "longer"
            recs.append(Recommendation(
                id=str(uuid.uuid4()),
                recommendation_type="duration",
                title=f"Make videos {direction} — target {ideal_range_str}",
                description=(
                    f"Your best-performing videos are in the {perf.top_bucket.replace('_',' ')} bucket "
                    f"({ideal_range_str}), but your channel average is {avg_duration:.0f}s. "
                    f"Shift towards {ideal_range_str} for better completion rates."
                ),
                priority="high",
                confidence=0.85,
                platform=p,
                channel_id=channel_id,
                video_id=None,
                supporting_metrics={
                    "avg_duration":       round(avg_duration, 1),
                    "top_bucket":         perf.top_bucket,
                    "ideal_range":        ideal_range_str,
                },
            ))
            insights.append(
                f"Your {perf.top_bucket.replace('_',' ')} videos ({ideal_range_str}) achieve the highest completion rate."
            )
        else:
            insights.append(
                f"Your average duration ({avg_duration:.0f}s) is within the best-performing range ({ideal_range_str}). "
                "Focus on improving pacing within that range."
            )

    # 2. Platform alignment check
    if avg_duration > 0 and not (plat_ideal[0] <= avg_duration <= plat_ideal[1]):
        direction = "shorter" if avg_duration > plat_ideal[1] else "longer"
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="duration",
            title=f"Videos are {direction} than {platform} platform ideal",
            description=(
                f"{platform.title()} content typically performs best at {plat_ideal_str}. "
                f"Your average is {avg_duration:.0f}s. "
                + (
                    "Very long content may lose algorithm favour — consider tighter editing."
                    if direction == "shorter"
                    else "Very short content may not signal enough watch-time to the algorithm."
                )
            ),
            priority="medium",
            confidence=0.72,
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={
                "avg_duration":    round(avg_duration, 1),
                "platform_ideal":  plat_ideal_str,
            },
        ))

    # 3. Pacing — check if lowest-completion bucket is the most-used
    if perf.duration_buckets:
        worst_bucket = min(perf.duration_buckets, key=lambda b: b.avg_completion)
        most_used    = max(perf.duration_buckets, key=lambda b: b.video_count)
        if worst_bucket.bucket == most_used.bucket and most_used.video_count >= 3:
            recs.append(Recommendation(
                id=str(uuid.uuid4()),
                recommendation_type="pacing",
                title=f"Your most-used duration range underperforms — review pacing",
                description=(
                    f"Most of your videos are in the '{most_used.bucket.replace('_',' ')}' range "
                    f"({most_used.duration_range[0]}–{most_used.duration_range[1]}s) which has the lowest "
                    f"completion rate ({worst_bucket.avg_completion:.1f}%). "
                    "Consider cutting dead segments or experimenting with a different length."
                ),
                priority="medium",
                confidence=0.78,
                platform=p,
                channel_id=channel_id,
                video_id=None,
                supporting_metrics={
                    "most_used_bucket":      most_used.bucket,
                    "bucket_completion_rate": round(worst_bucket.avg_completion, 1),
                    "video_count":            most_used.video_count,
                },
            ))

    # 4. Short-form specific advice
    if p == "tiktok" and avg_duration > 90:
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="duration",
            title="Try shorter TikTok content (under 60s)",
            description=(
                f"Your TikTok average of {avg_duration:.0f}s exceeds the high-engagement sweet spot. "
                "TikTok's algorithm heavily promotes replays — videos under 60s get replayed more often, "
                "boosting watch-time metrics without requiring a longer video."
            ),
            priority="medium",
            confidence=0.75,
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={"avg_duration": round(avg_duration, 1)},
        ))

    insights += perf.insights

    logger.info(
        "[DurationAdvisor] channel=%s platform=%s avg_dur=%.1fs top_bucket=%s recs=%d",
        channel_id, p, avg_duration, perf.top_bucket, len(recs),
    )

    return DurationAdviceResult(
        current_avg_duration=round(avg_duration, 1),
        ideal_range=ideal_range_str,
        platform_ideal=plat_ideal_str,
        top_bucket=perf.top_bucket,
        recommendations=recs,
        bucket_stats=bucket_stats,
        insights=insights,
    )
