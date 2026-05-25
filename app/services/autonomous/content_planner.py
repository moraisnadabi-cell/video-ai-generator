"""
Content Planner.

Produces a 7-day content plan with suggested formats, hook styles,
posting cadence, and topic directions.

All functions are pure — no DB access.

Input:
  video_performances: [{viral_score, hook_type, duration_seconds, completion_rate,
                        engagement_rate, title, published_at}]
  strategy_report:    StrategyReport (dataclass) or dict with same keys
  platform: str
  channel_id: str
"""
from __future__ import annotations
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Days with typically higher engagement on short-form platforms
_PRIME_DAYS: Dict[str, List[str]] = {
    "youtube": ["Tuesday", "Thursday", "Saturday"],
    "tiktok":  ["Tuesday", "Friday",   "Sunday"],
}

_CADENCE_MAP = {
    "strong":   "3–4 videos/week",
    "growing":  "3 videos/week",
    "stable":   "2 videos/week",
    "at_risk":  "1–2 videos/week — focus on quality",
    "declining": "1 video/week — quality over quantity",
}

_CONTENT_MIX_TEMPLATES: Dict[str, List[Dict[str, Any]]] = {
    "youtube": [
        {"type": "educational", "weight": 0.40, "description": "Deep-dive instructional content"},
        {"type": "viral",       "weight": 0.35, "description": "High-hook entertainment/story content"},
        {"type": "engagement",  "weight": 0.25, "description": "Q&A, polls, audience interaction"},
    ],
    "tiktok": [
        {"type": "viral",       "weight": 0.50, "description": "Fast-hook entertainment content"},
        {"type": "trend",       "weight": 0.30, "description": "Trend participation and remixes"},
        {"type": "educational", "weight": 0.20, "description": "Quick tips and how-tos"},
    ],
}


@dataclass
class ContentSlot:
    day:              str
    suggested_format: str
    hook_style:       str
    priority:         str   # primary | secondary | optional
    rationale:        str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "day": self.day,
            "suggested_format": self.suggested_format,
            "hook_style": self.hook_style,
            "priority": self.priority,
            "rationale": self.rationale,
        }


@dataclass
class ContentPlanResult:
    planning_horizon:  str
    suggested_cadence: str
    content_mix:       List[Dict[str, Any]]
    topic_directions:  List[str]
    avoid_patterns:    List[str]
    weekly_schedule:   List[ContentSlot]
    insights:          List[str]


def _safe_mean(vals: List[float]) -> float:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else 0.0


def _best_hook(videos: List[Dict[str, Any]]) -> Optional[str]:
    scores: Dict[str, List[float]] = defaultdict(list)
    for v in videos:
        ht = v.get("hook_type", "unknown")
        vs = v.get("viral_score")
        if vs is not None:
            scores[ht].append(float(vs))
    avgs = {ht: _safe_mean(vals) for ht, vals in scores.items() if len(vals) >= 1}
    return max(avgs, key=avgs.__getitem__) if avgs else "curiosity"


def _worst_hook(videos: List[Dict[str, Any]]) -> Optional[str]:
    scores: Dict[str, List[float]] = defaultdict(list)
    for v in videos:
        ht = v.get("hook_type", "unknown")
        vs = v.get("viral_score")
        if vs is not None:
            scores[ht].append(float(vs))
    avgs = {ht: _safe_mean(vals) for ht, vals in scores.items() if len(vals) >= 2}
    return min(avgs, key=avgs.__getitem__) if avgs else None


def _build_schedule(
    prime_days: List[str],
    best_hook: str,
    cadence_label: str,
    overall_health: str,
) -> List[ContentSlot]:
    slots: List[ContentSlot] = []

    # Determine number of posts from cadence label
    n_posts = 2
    if "3–4" in cadence_label:
        n_posts = 3
    elif "3" in cadence_label:
        n_posts = 3
    elif "1–2" in cadence_label:
        n_posts = 1
    elif "1 " in cadence_label:
        n_posts = 1

    # Choose posting days
    chosen_days = prime_days[:n_posts]
    if len(chosen_days) < n_posts:
        for d in _DAY_NAMES:
            if d not in chosen_days:
                chosen_days.append(d)
            if len(chosen_days) >= n_posts:
                break

    hook_rotation = [best_hook, "curiosity", "question", "number", "story"]

    for i, day in enumerate(chosen_days):
        hook = hook_rotation[i % len(hook_rotation)]
        priority = "primary" if i == 0 else ("secondary" if i == 1 else "optional")
        slots.append(ContentSlot(
            day=day,
            suggested_format="short-form viral" if i == 0 else "educational short",
            hook_style=hook,
            priority=priority,
            rationale=(
                f"High-engagement day for this platform. "
                f"'{hook}' hook style recommended based on channel data."
            ),
        ))

    return slots


def _topic_directions(
    videos: List[Dict[str, Any]],
    overall_health: str,
) -> List[str]:
    directions = [
        "Focus on your top-performing niche — double down on proven topics.",
        "Create a 'part 2' or follow-up to your highest-viewed video.",
        "Address a common question from your audience in the comments.",
    ]
    if overall_health in ("at_risk", "declining"):
        directions.insert(0, "Experiment with a new topic area outside your current niche.")
    return directions


def plan(
    video_performances: List[Dict[str, Any]],
    overall_health: str,
    platform: str,
    channel_id: str,
) -> ContentPlanResult:
    p = platform.lower()
    prime_days = _PRIME_DAYS.get(p, _PRIME_DAYS["youtube"])
    content_mix = _CONTENT_MIX_TEMPLATES.get(p, _CONTENT_MIX_TEMPLATES["youtube"])
    cadence = _CADENCE_MAP.get(overall_health, "2 videos/week")
    insights: List[str] = []

    best_hook = _best_hook(video_performances) if video_performances else "curiosity"
    worst_hook = _worst_hook(video_performances)

    avoid: List[str] = []
    if worst_hook:
        avoid.append(f"Avoid '{worst_hook}' hook style — underperforming in your data.")
    if overall_health == "declining":
        avoid.append("Avoid repeating the same topic format until performance recovers.")

    schedule = _build_schedule(prime_days, best_hook, cadence, overall_health)
    topic_dirs = _topic_directions(video_performances, overall_health)

    insights.append(f"Recommended posting cadence: {cadence}.")
    insights.append(f"Best-performing hook to lead with: '{best_hook}'.")
    if prime_days:
        insights.append(f"Prime posting days on {p}: {', '.join(prime_days[:3])}.")

    logger.info(
        "[ContentPlanner] channel=%s platform=%s health=%s slots=%d",
        channel_id, p, overall_health, len(schedule),
    )

    return ContentPlanResult(
        planning_horizon="7 days",
        suggested_cadence=cadence,
        content_mix=content_mix,
        topic_directions=topic_dirs,
        avoid_patterns=avoid,
        weekly_schedule=schedule,
        insights=insights,
    )
