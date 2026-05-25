"""
Posting Strategy Engine.

Analyses publishing time patterns and engagement correlation to recommend
optimal posting windows and consistency improvements.

All functions are pure — no DB access.

Input:  list of video dicts with published_at (datetime), engagement_rate, views
Output: PostingStrategyResult with time-window analysis and Recommendation objects.
"""
from __future__ import annotations
import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.recommendation.recommendation_engine import Recommendation

logger = logging.getLogger(__name__)

_DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Minimum videos to draw posting-time conclusions
_MIN_VIDEOS = 5


@dataclass
class PostingStrategyResult:
    best_days:          List[str]
    best_hours:         List[int]
    posting_frequency:  str        # daily | 3x/week | weekly | irregular
    consistency_score:  float      # 0–1
    recommendations:    List[Recommendation]
    insights:           List[str]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _classify_frequency(videos: List[Dict]) -> str:
    """Classify posting frequency from published_at timestamps."""
    dates = sorted([
        v["published_at"] for v in videos
        if v.get("published_at") is not None
    ])
    if len(dates) < 2:
        return "irregular"

    gaps = [
        (dates[i] - dates[i - 1]).total_seconds() / 86400
        for i in range(1, len(dates))
    ]
    avg_gap = sum(gaps) / len(gaps)

    if avg_gap <= 1.5:
        return "daily"
    if avg_gap <= 3.5:
        return "3x/week"
    if avg_gap <= 9:
        return "weekly"
    return "irregular"


def _consistency_score(videos: List[Dict]) -> float:
    """0–1 score: 1 = perfectly regular spacing, 0 = chaotic."""
    dates = sorted([
        v["published_at"] for v in videos
        if v.get("published_at") is not None
    ])
    if len(dates) < 3:
        return 0.5
    gaps = [
        (dates[i] - dates[i - 1]).total_seconds() / 86400
        for i in range(1, len(dates))
    ]
    mean_gap = sum(gaps) / len(gaps)
    if mean_gap == 0:
        return 1.0
    variance = sum((g - mean_gap) ** 2 for g in gaps) / len(gaps)
    cv = (variance ** 0.5) / mean_gap  # coefficient of variation
    return round(max(0.0, min(1.0, 1.0 - cv)), 2)


def _best_slots(
    videos: List[Dict],
    top_n: int = 2,
) -> tuple:
    """Return (best_days, best_hours) by average engagement."""
    day_eng:  Dict[int, List[float]] = defaultdict(list)
    hour_eng: Dict[int, List[float]] = defaultdict(list)

    for v in videos:
        pub = v.get("published_at")
        eng = v.get("engagement_rate") or 0.0
        if pub is None or eng == 0:
            continue
        day_eng[pub.weekday()].append(eng)
        hour_eng[pub.hour].append(eng)

    def avg_dict(d: Dict[int, List[float]]) -> Dict[int, float]:
        return {k: sum(vals) / len(vals) for k, vals in d.items() if vals}

    day_avgs  = avg_dict(day_eng)
    hour_avgs = avg_dict(hour_eng)

    best_days = [
        _DAY_NAMES[d]
        for d in sorted(day_avgs, key=day_avgs.get, reverse=True)[:top_n]  # type: ignore[arg-type]
    ]
    best_hours = sorted(hour_avgs, key=hour_avgs.get, reverse=True)[:top_n]  # type: ignore[arg-type]

    return best_days, best_hours


# ── Core analysis ─────────────────────────────────────────────────────────────

def analyse(
    videos: List[Dict[str, Any]],
    platform: str,
    channel_id: str,
) -> PostingStrategyResult:
    """
    Generate posting strategy recommendations from video publishing history.

    videos: list of dicts with published_at (datetime), engagement_rate, views
    """
    p = platform.lower()
    recs: List[Recommendation] = []
    insights: List[str] = []

    if len(videos) < _MIN_VIDEOS:
        insights.append(
            f"Only {len(videos)} video(s) available — post at least {_MIN_VIDEOS} to detect posting patterns."
        )
        return PostingStrategyResult(
            best_days=[],
            best_hours=[],
            posting_frequency="insufficient_data",
            consistency_score=0.0,
            recommendations=[],
            insights=insights,
        )

    frequency    = _classify_frequency(videos)
    consistency  = _consistency_score(videos)
    best_days, best_hours = _best_slots(videos)

    # ── Recommendations ───────────────────────────────────────────────────────

    # 1. Best time slots
    if best_days and best_hours:
        hours_str = ", ".join(f"{h:02d}:00" for h in best_hours)
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="posting",
            title=f"Post on {' and '.join(best_days)} at {hours_str}",
            description=(
                f"Your highest-engagement videos were published on {', '.join(best_days)} "
                f"around {hours_str}. Schedule upcoming content in these windows to benefit from "
                "peak audience activity."
            ),
            priority="medium",
            confidence=min(0.85, 0.50 + len(videos) * 0.01),
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={
                "best_days":  best_days,
                "best_hours": best_hours,
                "sample_size": len(videos),
            },
        ))
        insights.append(
            f"Best posting days: {', '.join(best_days)}. Best hours: {', '.join(f'{h}:00' for h in best_hours)}."
        )

    # 2. Consistency
    if consistency < 0.50:
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="posting",
            title="Establish a consistent posting schedule",
            description=(
                f"Posting consistency score: {consistency:.0%}. "
                "Irregular publishing confuses the algorithm and reduces subscriber expectations. "
                "Commit to a fixed schedule — even once a week, consistently, beats sporadic bursts."
            ),
            priority="high",
            confidence=0.88,
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={
                "consistency_score": consistency,
                "posting_frequency": frequency,
            },
        ))
        insights.append(
            f"Consistency score is {consistency:.0%} — audience and algorithm both benefit from predictable publishing."
        )
    elif consistency >= 0.80:
        insights.append(f"Excellent posting consistency ({consistency:.0%}) — keep it up.")

    # 3. Frequency advice
    if frequency == "irregular":
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="posting",
            title="Increase posting frequency to at least 1x per week",
            description=(
                "Your current posting frequency is irregular. "
                f"{platform.title()} rewards consistent uploaders with better reach. "
                "Aim for a minimum of one video per week and batch-produce content to maintain schedule."
            ),
            priority="high",
            confidence=0.82,
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={"posting_frequency": frequency},
        ))
    elif frequency == "daily" and p == "youtube":
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="posting",
            title="Daily posting may dilute quality — consider 3–4x per week",
            description=(
                "Daily publishing on YouTube risks quality inconsistency. "
                "3–4 high-quality videos per week typically outperform 7 rushed ones. "
                "Focus on depth and retention per video rather than raw frequency."
            ),
            priority="low",
            confidence=0.65,
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={"posting_frequency": frequency},
        ))

    logger.info(
        "[PostingStrategy] channel=%s platform=%s freq=%s consistency=%.2f recs=%d",
        channel_id, p, frequency, consistency, len(recs),
    )

    return PostingStrategyResult(
        best_days=best_days,
        best_hours=best_hours,
        posting_frequency=frequency,
        consistency_score=consistency,
        recommendations=recs,
        insights=insights,
    )
