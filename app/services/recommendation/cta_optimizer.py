"""
CTA Optimizer.

Analyses audience retention near the end of videos to detect CTA placement
problems and recommend optimal call-to-action timing.

All functions are pure — no DB access.

Input:  retention curve + video duration
Output: CTAAnalysisResult with placement recommendation and Recommendation objects.
"""
from __future__ import annotations
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.recommendation.recommendation_engine import Recommendation

logger = logging.getLogger(__name__)

# The "final zone" — last N% of video where CTA typically lives
_CTA_ZONE_START = 0.70   # 70% through
_CTA_ZONE_END   = 0.90   # 90% through (not the very last frame)


@dataclass
class CTAAnalysisResult:
    avg_completion_rate:  float
    late_exit_detected:   bool
    suggested_cta_window: str
    recommendations:      List[Recommendation]
    insights:             List[str]


# ── Internal helpers ──────────────────────────────────────────────────────────

def _retention_at_pct(curve: List[Dict], pct: float) -> Optional[float]:
    """Return interpolated retention at `pct` fraction of video."""
    if not curve:
        return None
    max_s = max(p["timestamp_second"] for p in curve)
    target = max_s * pct
    for i, point in enumerate(curve):
        if point["timestamp_second"] >= target:
            if i == 0:
                return point["retention_percentage"]
            prev = curve[i - 1]
            span = point["timestamp_second"] - prev["timestamp_second"]
            if span == 0:
                return point["retention_percentage"]
            t = (target - prev["timestamp_second"]) / span
            return prev["retention_percentage"] + t * (
                point["retention_percentage"] - prev["retention_percentage"]
            )
    return curve[-1]["retention_percentage"]


def _drop_rate_in_zone(curve: List[Dict], start_pct: float, end_pct: float) -> float:
    """Total retention drop within a percentage zone of the video."""
    ret_start = _retention_at_pct(curve, start_pct)
    ret_end   = _retention_at_pct(curve, end_pct)
    if ret_start is None or ret_end is None:
        return 0.0
    return max(0.0, ret_start - ret_end)


# ── Core analysis ─────────────────────────────────────────────────────────────

def analyse(
    curves: List[List[Dict[str, Any]]],  # list of retention curves (one per video)
    completion_rates: List[float],
    platform: str,
    channel_id: str,
) -> CTAAnalysisResult:
    """
    Analyse CTA placement effectiveness across channel videos.

    curves:           list of retention curves per video (sorted by timestamp_second)
    completion_rates: list of completion rates matching each curve
    platform:         "youtube" | "tiktok"
    channel_id:       channel identifier
    """
    p = platform.lower()
    recs: List[Recommendation] = []
    insights: List[str] = []

    avg_comp = (
        sum(completion_rates) / len(completion_rates) if completion_rates else 0.0
    )

    # Analyse the CTA zone drop across all curves
    cta_drops = []
    mid_retentions = []
    for curve in curves:
        if not curve:
            continue
        drop = _drop_rate_in_zone(curve, _CTA_ZONE_START, _CTA_ZONE_END)
        cta_drops.append(drop)
        mid = _retention_at_pct(curve, 0.50)
        if mid is not None:
            mid_retentions.append(mid)

    avg_cta_drop = sum(cta_drops) / len(cta_drops) if cta_drops else 0.0
    avg_mid      = sum(mid_retentions) / len(mid_retentions) if mid_retentions else 0.0

    # Late exit = strong mid retention but large CTA-zone drop
    late_exit = avg_mid > 50 and avg_cta_drop > 20

    # Suggested window: slightly earlier to capture more viewers
    if late_exit:
        suggested = "70%–80% of video duration"
    elif avg_comp < 35:
        suggested = "60%–70% of video duration"
    else:
        suggested = "75%–85% of video duration"

    if late_exit:
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="cta",
            title="Move your CTA before the audience exits",
            description=(
                f"Mid-video retention is healthy ({avg_mid:.1f}%) but drops {avg_cta_drop:.1f}% "
                f"in the CTA zone (70–90% of video). Your audience leaves before your CTA fires. "
                f"Place your call-to-action at {suggested} to capture more engaged viewers."
            ),
            priority="high",
            confidence=0.88,
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={
                "avg_mid_retention":    round(avg_mid, 1),
                "avg_cta_zone_drop":    round(avg_cta_drop, 1),
                "avg_completion_rate":  round(avg_comp, 1),
            },
        ))
        insights.append(
            f"Audience retention is {avg_mid:.1f}% at the midpoint but drops {avg_cta_drop:.1f}% "
            f"in the CTA zone — your CTA is arriving too late."
        )

    elif avg_comp < 35:
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="cta",
            title="Front-load your CTA — low completion rate detected",
            description=(
                f"Completion rate averages {avg_comp:.1f}% across your channel. "
                "Most viewers leave before the end. Place your primary CTA at 60–70% of video "
                "length and use a secondary mention at 30% to capture early leavers."
            ),
            priority="high",
            confidence=0.82,
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={"avg_completion_rate": round(avg_comp, 1)},
        ))
        insights.append(
            f"Low completion rate ({avg_comp:.1f}%) means most viewers never reach a late-placed CTA."
        )

    else:
        recs.append(Recommendation(
            id=str(uuid.uuid4()),
            recommendation_type="cta",
            title="CTA placement looks adequate — consider A/B testing timing",
            description=(
                f"Completion rate is {avg_comp:.1f}% and CTA-zone drop is {avg_cta_drop:.1f}%. "
                "No major CTA placement issue detected. Test placing the CTA 5–10% earlier than current "
                "to see if it increases click-through without hurting retention."
            ),
            priority="low",
            confidence=0.60,
            platform=p,
            channel_id=channel_id,
            video_id=None,
            supporting_metrics={
                "avg_completion_rate": round(avg_comp, 1),
                "avg_cta_zone_drop":   round(avg_cta_drop, 1),
            },
        ))
        insights.append(f"CTA zone analysis: {avg_cta_drop:.1f}% drop in the 70–90% window.")

    insights.append(f"Suggested CTA window: {suggested}.")

    logger.info(
        "[CTAOptimizer] channel=%s platform=%s late_exit=%s avg_comp=%.1f cta_drop=%.1f recs=%d",
        channel_id, p, late_exit, avg_comp, avg_cta_drop, len(recs),
    )

    return CTAAnalysisResult(
        avg_completion_rate=round(avg_comp, 1),
        late_exit_detected=late_exit,
        suggested_cta_window=suggested,
        recommendations=recs,
        insights=insights,
    )
