"""
Hook Recommendation System.

Analyses historical hook-type → early-retention correlations and recommends
the most effective hook styles for a channel.

All functions are pure — no DB access.

Input:  list of video dicts with keys:
          title, description, early_retention (float, 0–100)
Output: HookRecommendationResult with ranked hook types and Recommendation objects.
"""
from __future__ import annotations
import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.intelligence.hook_analyzer import analyze as detect_hook, _HOOK_BASELINE
from app.services.recommendation.recommendation_engine import Recommendation

logger = logging.getLogger(__name__)

# Minimum videos per hook type to draw conclusions
_MIN_SAMPLE = 2


@dataclass
class HookPerformance:
    hook_type:          str
    avg_early_retention: float
    sample_count:        int
    baseline:            float   # expected retention from hook_analyzer
    delta:               float   # avg_early_retention - baseline

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hook_type":           self.hook_type,
            "avg_early_retention": round(self.avg_early_retention, 1),
            "sample_count":        self.sample_count,
            "baseline":            self.baseline,
            "delta":               round(self.delta, 1),
        }


@dataclass
class HookRecommendationResult:
    top_hook_type:       str
    avg_retention_delta: float
    hook_performance:    List[HookPerformance]
    recommendations:     List[Recommendation]
    insights:            List[str]


# ── Core analysis ─────────────────────────────────────────────────────────────

def analyse(
    videos: List[Dict[str, Any]],
    platform: str,
    channel_id: str,
) -> HookRecommendationResult:
    """
    Correlate hook types with early retention across a channel's video history.

    videos: list of dicts with at least: title, description, early_retention
    """
    p = platform.lower()

    # Detect hook type for each video and bucket by hook type
    buckets: Dict[str, List[float]] = defaultdict(list)
    for v in videos:
        ha = detect_hook(
            title=v.get("title") or "",
            description=v.get("description") or "",
        )
        ret = v.get("early_retention")
        if ret is not None and ret > 0:
            buckets[ha.primary_hook].append(float(ret))

    performances: List[HookPerformance] = []
    for hook_type, retentions in buckets.items():
        if len(retentions) < _MIN_SAMPLE:
            continue
        avg = sum(retentions) / len(retentions)
        baseline = _HOOK_BASELINE.get(hook_type, _HOOK_BASELINE["unknown"])
        performances.append(HookPerformance(
            hook_type=hook_type,
            avg_early_retention=round(avg, 1),
            sample_count=len(retentions),
            baseline=baseline,
            delta=round(avg - baseline, 1),
        ))

    performances.sort(key=lambda h: h.avg_early_retention, reverse=True)

    recs: List[Recommendation] = []
    insights: List[str] = []

    if not performances:
        insights.append("Not enough video history to detect hook performance patterns.")
        return HookRecommendationResult(
            top_hook_type="unknown",
            avg_retention_delta=0.0,
            hook_performance=[],
            recommendations=[],
            insights=insights,
        )

    top = performances[0]
    worst = performances[-1] if len(performances) > 1 else None

    # Best hook recommendation
    recs.append(Recommendation(
        id=str(uuid.uuid4()),
        recommendation_type="hook",
        title=f"Use '{top.hook_type}' hooks — they perform best on your channel",
        description=(
            f"'{top.hook_type.replace('_',' ').title()}' hooks average {top.avg_early_retention:.1f}% "
            f"early retention on your channel (+{top.delta:.1f}% above baseline). "
            f"Based on {top.sample_count} videos. Use this style in your next 3–5 uploads and track results."
        ),
        priority="high",
        confidence=min(0.95, 0.60 + top.sample_count * 0.05),
        platform=p,
        channel_id=channel_id,
        video_id=None,
        supporting_metrics=top.to_dict(),
    ))

    if worst and worst.delta < -5:
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="hook",
            title=f"Avoid '{worst.hook_type}' hooks — underperforming on your channel",
            description=(
                f"'{worst.hook_type.replace('_',' ').title()}' hooks average {worst.avg_early_retention:.1f}% "
                f"early retention ({worst.delta:.1f}% below baseline) across {worst.sample_count} videos. "
                "This style is not resonating with your audience — consider switching hook approach."
            ),
            priority="medium",
            confidence=min(0.90, 0.55 + worst.sample_count * 0.05),
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics=worst.to_dict(),
        ))

    # Pacing recommendation based on overall early retention
    all_retentions = [p.avg_early_retention for p in performances]
    channel_avg = sum(all_retentions) / len(all_retentions)
    if channel_avg < 60:
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="hook",
            title="Open with immediate value — cut the intro",
            description=(
                f"Channel-wide early retention averages {channel_avg:.1f}% — below the 60% target. "
                "Remove any slow intro, logo animation, or greeting. Start your video at the point of highest tension or value."
            ),
            priority="high",
            confidence=0.85,
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={"channel_avg_early_retention": round(channel_avg, 1)},
        ))

    # Build insights
    insights.append(
        f"Best hook type for your channel: '{top.hook_type}' ({top.avg_early_retention:.1f}% avg early retention)."
    )
    if len(performances) >= 3:
        spread = performances[0].avg_early_retention - performances[-1].avg_early_retention
        insights.append(
            f"Hook type makes a {spread:.1f}% difference in early retention on your channel."
        )
    if channel_avg >= 70:
        insights.append("Your hooks are performing above average — focus on mid-video retention next.")

    logger.info(
        "[HookRecommender] channel=%s platform=%s top_hook=%s delta=%.1f recs=%d",
        channel_id, p, top.hook_type, top.delta, len(recs),
    )

    return HookRecommendationResult(
        top_hook_type=top.hook_type,
        avg_retention_delta=top.delta,
        hook_performance=performances,
        recommendations=recs,
        insights=insights,
    )
