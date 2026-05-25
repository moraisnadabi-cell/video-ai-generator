"""
Core Recommendation Engine.

Analyses multi-signal analytics data and emits a prioritised list of
actionable Recommendation objects.  All functions are pure — no DB access.

Signals evaluated:
  • retention classification (weak_hook, cliff_drop, late_cta_exit, …)
  • completion rate vs platform benchmark
  • hook performance delta
  • engagement rate vs platform benchmark
  • viral score classification
  • channel trend direction
  • duration bucket fit
  • posting consistency
"""
from __future__ import annotations
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Platform benchmarks ───────────────────────────────────────────────────────

_BENCH: Dict[str, Dict[str, float]] = {
    "youtube": {"comp_low": 30.0, "comp_high": 55.0, "eng_low": 1.0,  "eng_high": 4.0},
    "tiktok":  {"comp_low": 40.0, "comp_high": 75.0, "eng_low": 3.0,  "eng_high": 10.0},
}
_DEFAULT_BENCH = _BENCH["youtube"]


def _bench(platform: str) -> Dict[str, float]:
    return _BENCH.get(platform.lower(), _DEFAULT_BENCH)


# ── Result type ───────────────────────────────────────────────────────────────

@dataclass
class Recommendation:
    id:                  str
    recommendation_type: str        # hook|cta|duration|engagement|retention|posting|pacing
    title:               str
    description:         str
    priority:            str        # critical|high|medium|low
    confidence:          float      # 0–1
    platform:            str
    channel_id:          str
    video_id:            Optional[str]
    supporting_metrics:  Dict[str, Any]
    generated_at:        datetime   = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id":                  self.id,
            "recommendation_type": self.recommendation_type,
            "title":               self.title,
            "description":         self.description,
            "priority":            self.priority,
            "confidence":          self.confidence,
            "platform":            self.platform,
            "channel_id":          self.channel_id,
            "video_id":            self.video_id,
            "supporting_metrics":  self.supporting_metrics,
            "generated_at":        self.generated_at.isoformat(),
            "is_active":           True,
        }


def _rec(
    rec_type: str,
    title: str,
    description: str,
    priority: str,
    confidence: float,
    platform: str,
    channel_id: str,
    metrics: Dict[str, Any],
    video_id: Optional[str] = None,
) -> Recommendation:
    return Recommendation(
        id=str(uuid.uuid4()),
        recommendation_type=rec_type,
        title=title,
        description=description,
        priority=priority,
        confidence=confidence,
        platform=platform,
        channel_id=channel_id,
        video_id=video_id,
        supporting_metrics=metrics,
    )


# ── Signal checkers ───────────────────────────────────────────────────────────

def _check_retention(
    retention: Dict[str, Any],
    platform: str,
    channel_id: str,
    video_id: Optional[str],
) -> List[Recommendation]:
    out = []
    b = _bench(platform)
    classification = retention.get("classification", "")
    hook_ret        = retention.get("hook_retention", 100.0)
    early_ret       = retention.get("early_retention", 100.0)
    comp_rate       = retention.get("completion_rate", 0.0)
    avg_drop        = retention.get("avg_drop_rate", 0.0)
    drop_points     = retention.get("drop_points", [])

    if classification == "weak_hook":
        out.append(_rec(
            "hook",
            "Strengthen your video hook",
            f"Your audience lost {100 - hook_ret:.1f}% of viewers in the first 15 seconds. "
            "Open with an immediate value statement, bold visual, or curiosity gap to keep them watching.",
            "critical", 0.92, platform, channel_id,
            {"hook_retention": hook_ret, "hook_loss": 100 - hook_ret},
            video_id,
        ))

    if classification == "cliff_drop":
        critical_drops = [dp for dp in drop_points if dp.get("severity") == "critical"]
        positions = ", ".join(f"{dp['timestamp_second']}s" for dp in critical_drops[:3])
        out.append(_rec(
            "pacing",
            "Fix sudden viewer drop-off",
            f"A cliff-drop in retention was detected at {positions}. "
            "Review transitions, scene changes, or topic shifts at these points — viewers are abandoning abruptly.",
            "critical", 0.90, platform, channel_id,
            {"drop_positions": positions, "drop_points": critical_drops[:3]},
            video_id,
        ))

    if classification == "late_cta_exit":
        out.append(_rec(
            "cta",
            "Move your CTA earlier",
            "Strong mid-video retention but viewers leave before your call-to-action. "
            "Try placing your CTA at 75–85% of video duration rather than at the very end.",
            "high", 0.85, platform, channel_id,
            {"completion_rate": comp_rate},
            video_id,
        ))

    if comp_rate < b["comp_low"] and classification not in ("weak_hook", "cliff_drop"):
        out.append(_rec(
            "retention",
            "Improve overall completion rate",
            f"Completion rate ({comp_rate:.1f}%) is below the {platform} benchmark "
            f"({b['comp_low']}–{b['comp_high']}%). "
            "Consider tighter editing, removing slow sections, and adding re-engagement moments mid-video.",
            "high", 0.80, platform, channel_id,
            {"completion_rate": comp_rate, "benchmark_low": b["comp_low"]},
            video_id,
        ))

    if avg_drop > 2.5 and classification == "steady_decline":
        out.append(_rec(
            "pacing",
            "Tighten your pacing throughout",
            f"Average drop rate of {avg_drop:.2f}%/segment indicates steady viewer bleed. "
            "Reduce dead air, cut filler content, and add pattern interrupts every 15–20 seconds.",
            "medium", 0.78, platform, channel_id,
            {"avg_drop_rate": avg_drop},
            video_id,
        ))

    return out


def _check_engagement(
    snapshot: Dict[str, Any],
    platform: str,
    channel_id: str,
    video_id: Optional[str],
) -> List[Recommendation]:
    out = []
    b = _bench(platform)
    eng = snapshot.get("engagement_rate", 0.0)

    if eng == 0:
        return out

    if eng < b["eng_low"]:
        out.append(_rec(
            "engagement",
            "Boost engagement signals",
            f"Engagement rate ({eng:.2f}%) is below the {platform} minimum benchmark ({b['eng_low']}%). "
            "Add a direct call-to-like/comment within the first 30 seconds and ask a question to drive replies.",
            "high", 0.82, platform, channel_id,
            {"engagement_rate": eng, "benchmark_low": b["eng_low"]},
            video_id,
        ))
    elif eng < (b["eng_low"] + b["eng_high"]) / 2:
        out.append(_rec(
            "engagement",
            "Increase viewer interaction prompts",
            f"Engagement rate ({eng:.2f}%) is in the lower half of the {platform} range. "
            "Try pinning a comment, responding to early comments, or ending with an opinion-question.",
            "medium", 0.70, platform, channel_id,
            {"engagement_rate": eng},
            video_id,
        ))
    return out


def _check_viral_score(
    viral: Dict[str, Any],
    platform: str,
    channel_id: str,
    video_id: Optional[str],
) -> List[Recommendation]:
    out = []
    score          = viral.get("viral_score", 0.0)
    classification = viral.get("classification", "")
    weakest        = viral.get("weakest_factors", [])

    if classification in ("weak", "average") and weakest:
        factor_labels = {
            "retention_quality":  "audience retention",
            "engagement_rate":    "engagement signals",
            "watch_time_quality": "watch-time depth",
            "ctr":                "click-through rate",
            "view_velocity":      "early view momentum",
            "audience_stability": "retention consistency",
        }
        weak_readable = [factor_labels.get(f, f) for f in weakest]
        out.append(_rec(
            "retention",
            f"Strengthen weakest performance factors",
            f"Viral score {score:.0f}/100 ({classification}). "
            f"Weakest factors: {', '.join(weak_readable)}. "
            "Focus on these areas first for the highest score improvement.",
            "high" if classification == "weak" else "medium",
            0.85, platform, channel_id,
            {"viral_score": score, "weakest_factors": weakest},
            video_id,
        ))
    return out


def _check_trend(
    trend: Dict[str, Any],
    platform: str,
    channel_id: str,
) -> List[Recommendation]:
    out = []
    overall = trend.get("overall", "")
    span    = trend.get("time_span_days", 0)
    insights = trend.get("insights", [])

    if overall == "declining":
        out.append(_rec(
            "posting",
            "Channel performance is declining — review strategy",
            f"Channel metrics have been declining over the past {span:.0f} days. "
            "Analyse your last 5 videos for common drop-off patterns and test a new hook style or format.",
            "critical", 0.88, platform, channel_id,
            {"overall_trend": overall, "time_span_days": span},
        ))
    elif overall == "volatile":
        out.append(_rec(
            "posting",
            "Stabilise posting consistency",
            "Performance varies widely between videos — this signals inconsistent quality or posting schedule. "
            "Aim for consistent format, duration, and posting cadence to build audience expectations.",
            "high", 0.80, platform, channel_id,
            {"overall_trend": overall},
        ))
    elif overall == "stable" and span > 14:
        out.append(_rec(
            "posting",
            "Break the plateau — experiment with a new format",
            f"Channel has been stable for {span:.0f} days without growth. "
            "Try a different hook style, shorter format, or trending topic to reignite the algorithm.",
            "medium", 0.65, platform, channel_id,
            {"overall_trend": overall, "time_span_days": span},
        ))
    return out


# ── Main entry point ──────────────────────────────────────────────────────────

def generate(
    channel_id: str,
    platform: str,
    retention: Optional[Dict[str, Any]] = None,
    snapshot:  Optional[Dict[str, Any]] = None,
    viral:     Optional[Dict[str, Any]] = None,
    trend:     Optional[Dict[str, Any]] = None,
    video_id:  Optional[str] = None,
) -> List[Recommendation]:
    """
    Generate recommendations from analytics signals.

    All inputs are optional plain dicts matching the corresponding
    service output shapes.  Pass only what is available.
    """
    recs: List[Recommendation] = []
    p = platform.lower()

    if retention:
        recs += _check_retention(retention, p, channel_id, video_id)

    if snapshot:
        recs += _check_engagement(snapshot, p, channel_id, video_id)

    if viral:
        recs += _check_viral_score(viral, p, channel_id, video_id)

    if trend:
        recs += _check_trend(trend, p, channel_id)

    # Sort: critical first, then high, then medium, then low
    _order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    recs.sort(key=lambda r: _order.get(r.priority, 9))

    logger.info(
        "[RecommendationEngine] channel=%s platform=%s generated=%d",
        channel_id, platform, len(recs),
    )
    return recs
