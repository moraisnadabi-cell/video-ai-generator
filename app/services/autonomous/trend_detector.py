"""
Trend Detector.

Identifies rising performance signals within a channel's own data —
format trends, hook-type momentum, and posting-frequency effects.

All functions are pure — no DB access.

Input:
  video_performances: [{viral_score, hook_type, duration_seconds, completion_rate,
                        engagement_rate, views, published_at}]
  platform: str
  channel_id: str
"""
from __future__ import annotations
import uuid
import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MOMENTUM_THRESHOLD = 0.60   # score slope considered "strong" momentum
_RISE_WINDOW        = 5      # last N videos used for "recent" trend


@dataclass
class TrendOpportunity:
    id:                 str
    opportunity_type:   str   # hook_momentum | format_rising | engagement_spike |
                               # completion_improvement | duration_sweet_spot
    title:              str
    description:        str
    momentum_score:     float   # 0–1
    confidence:         float
    recommended_action: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "opportunity_type": self.opportunity_type,
            "title": self.title,
            "description": self.description,
            "momentum_score": self.momentum_score,
            "confidence": self.confidence,
            "recommended_action": self.recommended_action,
        }


@dataclass
class TrendDetectionResult:
    opportunities: List[TrendOpportunity]
    top_signal:    Optional[str]
    insights:      List[str]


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


def _sort_by_date(videos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def _key(v: Dict[str, Any]):
        pa = v.get("published_at")
        if pa is None:
            return datetime.min.replace(tzinfo=timezone.utc)
        return pa
    return sorted(videos, key=_key)


def _hook_momentum(videos: List[Dict[str, Any]]) -> List[TrendOpportunity]:
    opps: List[TrendOpportunity] = []
    by_hook: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for v in videos:
        ht = v.get("hook_type", "unknown")
        by_hook[ht].append(v)

    for hook_type, hvids in by_hook.items():
        if len(hvids) < 3:
            continue
        sorted_vids = _sort_by_date(hvids)
        scores = [float(v.get("viral_score", 0)) for v in sorted_vids if v.get("viral_score") is not None]
        if len(scores) < 3:
            continue
        slope = _linear_slope(scores)
        if slope < 0.4:
            continue

        momentum_score = min(1.0, slope / 3.0)
        recent_avg = _safe_mean(scores[-3:])
        opps.append(TrendOpportunity(
            id=str(uuid.uuid4()),
            opportunity_type="hook_momentum",
            title=f"'{hook_type}' hooks gaining momentum",
            description=(
                f"'{hook_type}' hook style shows +{slope:.1f} viral score growth per video. "
                f"Recent average: {recent_avg:.0f}/100."
            ),
            momentum_score=round(momentum_score, 2),
            confidence=min(0.90, 0.55 + len(scores) * 0.04),
            recommended_action=f"Increase '{hook_type}' hook usage — it's trending up for your audience.",
        ))

    return opps


def _engagement_spike(videos: List[Dict[str, Any]]) -> List[TrendOpportunity]:
    opps: List[TrendOpportunity] = []
    sorted_vids = _sort_by_date(videos)
    if len(sorted_vids) < 4:
        return opps

    eng_vals = [float(v.get("engagement_rate", 0)) for v in sorted_vids if v.get("engagement_rate") is not None]
    if len(eng_vals) < 4:
        return opps

    overall_avg = _safe_mean(eng_vals[:-_RISE_WINDOW])
    recent_avg  = _safe_mean(eng_vals[-_RISE_WINDOW:])

    if overall_avg > 0 and recent_avg > overall_avg * 1.4:
        lift = ((recent_avg - overall_avg) / overall_avg) * 100
        opps.append(TrendOpportunity(
            id=str(uuid.uuid4()),
            opportunity_type="engagement_spike",
            title="Engagement rate spiking in recent videos",
            description=(
                f"Recent engagement ({recent_avg:.2f}%) is {lift:.0f}% above your historical average "
                f"({overall_avg:.2f}%). Something is resonating — identify and replicate it."
            ),
            momentum_score=round(min(1.0, lift / 100), 2),
            confidence=0.78,
            recommended_action="Analyse your last 3–5 videos to identify what changed. Double down on it.",
        ))

    return opps


def _completion_improvement(videos: List[Dict[str, Any]]) -> List[TrendOpportunity]:
    opps: List[TrendOpportunity] = []
    sorted_vids = _sort_by_date(videos)
    comps = [float(v.get("completion_rate", 0)) for v in sorted_vids if v.get("completion_rate") is not None]
    if len(comps) < 4:
        return opps

    slope = _linear_slope(comps)
    if slope < 0.5:
        return opps

    recent_avg = _safe_mean(comps[-3:])
    opps.append(TrendOpportunity(
        id=str(uuid.uuid4()),
        opportunity_type="completion_improvement",
        title="Completion rates improving over time",
        description=(
            f"Completion rate trending up +{slope:.1f}%/video. "
            f"Recent average: {recent_avg:.1f}%."
        ),
        momentum_score=round(min(1.0, slope / 3.0), 2),
        confidence=0.72,
        recommended_action="Your pacing is improving. Keep the current editing style and note what changed.",
    ))

    return opps


def _duration_sweet_spot(videos: List[Dict[str, Any]], platform: str) -> List[TrendOpportunity]:
    opps: List[TrendOpportunity] = []
    if len(videos) < 5:
        return opps

    # Bucket durations and compare viral scores
    buckets: Dict[str, List[float]] = defaultdict(list)
    for v in videos:
        dur = v.get("duration_seconds")
        vs  = v.get("viral_score")
        if dur is None or vs is None:
            continue
        dur = float(dur)
        vs  = float(vs)
        if dur <= 30:
            buckets["≤30s"].append(vs)
        elif dur <= 60:
            buckets["31–60s"].append(vs)
        elif dur <= 120:
            buckets["61–120s"].append(vs)
        else:
            buckets[">120s"].append(vs)

    avgs = {b: _safe_mean(vals) for b, vals in buckets.items() if len(vals) >= 2}
    if len(avgs) < 2:
        return opps

    best_bucket = max(avgs, key=avgs.__getitem__)
    best_avg    = avgs[best_bucket]
    overall_avg = _safe_mean([a for a in avgs.values()])

    if best_avg > overall_avg * 1.25:
        opps.append(TrendOpportunity(
            id=str(uuid.uuid4()),
            opportunity_type="duration_sweet_spot",
            title=f"'{best_bucket}' videos outperform other durations",
            description=(
                f"Videos in the '{best_bucket}' range average {best_avg:.0f}/100 viral score, "
                f"{((best_avg - overall_avg) / max(overall_avg, 1)) * 100:.0f}% above other lengths."
            ),
            momentum_score=round(min(1.0, (best_avg - overall_avg) / max(overall_avg, 1)), 2),
            confidence=min(0.85, 0.50 + len(buckets[best_bucket]) * 0.05),
            recommended_action=f"Aim for '{best_bucket}' duration in upcoming videos.",
        ))

    return opps


def detect(
    video_performances: List[Dict[str, Any]],
    platform: str,
    channel_id: str,
) -> TrendDetectionResult:
    p = platform.lower()
    insights: List[str] = []

    if not video_performances:
        return TrendDetectionResult(
            opportunities=[],
            top_signal=None,
            insights=["Insufficient data to detect trends."],
        )

    all_opps: List[TrendOpportunity] = []
    all_opps += _hook_momentum(video_performances)
    all_opps += _engagement_spike(video_performances)
    all_opps += _completion_improvement(video_performances)
    all_opps += _duration_sweet_spot(video_performances, p)

    # Sort by momentum_score descending
    all_opps.sort(key=lambda x: x.momentum_score, reverse=True)

    top_signal = all_opps[0].title if all_opps else None

    insights.append(f"{len(all_opps)} trend signal(s) detected for {channel_id} on {p}.")
    if top_signal:
        insights.append(f"Strongest signal: {top_signal}.")
    if len(video_performances) < 5:
        insights.append("Trend confidence will improve as more videos are published.")

    logger.info(
        "[TrendDetector] channel=%s platform=%s opportunities=%d",
        channel_id, p, len(all_opps),
    )

    return TrendDetectionResult(
        opportunities=all_opps,
        top_signal=top_signal,
        insights=insights,
    )
