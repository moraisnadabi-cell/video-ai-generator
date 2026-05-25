"""
Insight Generator.

Synthesises analytics signals into creator-friendly narrative explanations.
Converts raw numbers and classifications into plain-language insights that
a content creator can act on immediately.

All functions are pure — no DB access.

Input:  aggregated analytics context (snapshots, viral score, retention, trend, hook)
Output: list of InsightMessage objects
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Result type ───────────────────────────────────────────────────────────────

@dataclass
class InsightMessage:
    category:    str   # hook | retention | engagement | trend | duration | cta | general
    message:     str   # Human-readable creator-facing text
    evidence:    str   # Short metric summary backing the insight
    importance:  str   # high | medium | low

    def to_dict(self) -> Dict[str, Any]:
        return {
            "category":   self.category,
            "message":    self.message,
            "evidence":   self.evidence,
            "importance": self.importance,
        }


# ── Individual insight generators ─────────────────────────────────────────────

def _hook_insight(retention: Dict[str, Any]) -> Optional[InsightMessage]:
    classification = retention.get("classification", "")
    hook_ret       = retention.get("hook_retention", 100.0)
    hook_loss      = 100.0 - hook_ret

    if classification == "strong_hook":
        return InsightMessage(
            category="hook",
            message="Your hook is working — viewers are staying through the opening.",
            evidence=f"{hook_loss:.1f}% viewer loss in first 15s (excellent).",
            importance="medium",
        )
    if classification == "weak_hook":
        return InsightMessage(
            category="hook",
            message="Fast intros outperform slow intros — cut your opening and get to the point immediately.",
            evidence=f"{hook_loss:.1f}% of your audience leaves in the first 15 seconds.",
            importance="high",
        )
    if hook_loss > 15:
        return InsightMessage(
            category="hook",
            message="Your intro is losing viewers before the content starts — lead with your strongest moment.",
            evidence=f"{hook_loss:.1f}% drop in first 15 seconds.",
            importance="high",
        )
    return None


def _retention_insight(retention: Dict[str, Any]) -> Optional[InsightMessage]:
    classification = retention.get("classification", "")
    comp_rate      = retention.get("completion_rate", 0.0)
    mid_ret        = retention.get("mid_retention", 0.0)
    avg_drop       = retention.get("avg_drop_rate", 0.0)

    if classification == "cliff_drop":
        return InsightMessage(
            category="retention",
            message="Audience retention improves when transitions are smooth — abrupt scene changes cause viewer exits.",
            evidence=f"A sudden retention cliff was detected. Completion rate: {comp_rate:.1f}%.",
            importance="high",
        )
    if classification == "late_cta_exit":
        return InsightMessage(
            category="cta",
            message="Your audience leaves before the CTA — move it earlier in the video to capture more clicks.",
            evidence=f"Mid retention {mid_ret:.1f}% but drops sharply near the end. Completion: {comp_rate:.1f}%.",
            importance="high",
        )
    if classification == "stable":
        return InsightMessage(
            category="retention",
            message="Your audience stays engaged consistently from start to finish — excellent watch behaviour.",
            evidence=f"Stable retention curve, avg drop rate {avg_drop:.2f}%/segment.",
            importance="low",
        )
    if comp_rate < 30:
        return InsightMessage(
            category="retention",
            message="Most viewers leave before finishing — tighter editing and mid-video pattern interrupts will help.",
            evidence=f"Completion rate: {comp_rate:.1f}%.",
            importance="high",
        )
    return None


def _engagement_insight(snapshot: Dict[str, Any], platform: str) -> Optional[InsightMessage]:
    eng = snapshot.get("engagement_rate", 0.0)
    if eng == 0:
        return None

    benchmarks = {
        "youtube": (1.0, 4.0),
        "tiktok":  (3.0, 10.0),
    }
    lo, hi = benchmarks.get(platform.lower(), (1.0, 4.0))

    if eng >= hi:
        return InsightMessage(
            category="engagement",
            message="High engagement — your audience is actively interacting. Double down on this content style.",
            evidence=f"Engagement rate {eng:.2f}% (above benchmark {hi}%).",
            importance="medium",
        )
    if eng < lo:
        return InsightMessage(
            category="engagement",
            message="Engagement is low — ask a direct question or opinion prompt within the first 30 seconds.",
            evidence=f"Engagement rate {eng:.2f}% (below {platform} minimum {lo}%).",
            importance="high",
        )
    return None


def _trend_insight(trend: Dict[str, Any]) -> Optional[InsightMessage]:
    overall = trend.get("overall", "")
    span    = trend.get("time_span_days", 0)

    messages = {
        "growing":   (
            "Your channel is on a positive growth trajectory — keep producing content in the same style.",
            "medium",
        ),
        "declining": (
            "Channel performance is declining — review your recent videos for common patterns and experiment with a new approach.",
            "high",
        ),
        "volatile": (
            "Performance varies widely between videos — consistent quality and posting schedule will stabilise growth.",
            "high",
        ),
        "recovering": (
            "Channel is recovering after a decline — recent videos are outperforming earlier ones. Maintain momentum.",
            "medium",
        ),
        "stable": (
            "Channel growth has plateaued — try a new hook style, topic angle, or collaboration to break out.",
            "medium",
        ),
    }
    if overall not in messages:
        return None

    msg, importance = messages[overall]
    return InsightMessage(
        category="trend",
        message=msg,
        evidence=f"Trend over {span:.0f} days: {overall}.",
        importance=importance,
    )


def _duration_insight(
    avg_duration: float,
    platform: str,
    top_bucket: Optional[str],
) -> Optional[InsightMessage]:
    if avg_duration == 0:
        return None

    if platform.lower() == "tiktok" and avg_duration < 30:
        return InsightMessage(
            category="duration",
            message="Short-form pacing performs well on TikTok — your video length is well-suited to the platform.",
            evidence=f"Average duration: {avg_duration:.0f}s.",
            importance="low",
        )
    if platform.lower() == "youtube" and avg_duration > 600:
        return InsightMessage(
            category="duration",
            message="Long videos reward engaged viewers — ensure pacing stays tight to avoid mid-video exits.",
            evidence=f"Average duration: {avg_duration:.0f}s.",
            importance="medium",
        )
    if top_bucket:
        return InsightMessage(
            category="duration",
            message=f"Your {top_bucket.replace('_',' ')} videos perform best — prioritise this length format.",
            evidence=f"Top-performing duration bucket on your channel: {top_bucket.replace('_',' ')}.",
            importance="medium",
        )
    return None


def _viral_score_insight(viral: Dict[str, Any]) -> Optional[InsightMessage]:
    score          = viral.get("viral_score", 0.0)
    classification = viral.get("classification", "")
    strongest      = viral.get("strongest_factors", [])

    if classification == "viral":
        return InsightMessage(
            category="general",
            message="This video has strong viral characteristics — promote it with paid boosts or cross-posting now.",
            evidence=f"Viral score {score:.0f}/100 ({classification}).",
            importance="high",
        )
    if classification == "weak" and strongest:
        factor_labels = {
            "retention_quality":  "retention",
            "engagement_rate":    "engagement",
            "watch_time_quality": "watch-time",
            "ctr":                "CTR",
            "view_velocity":      "view momentum",
            "audience_stability": "stability",
        }
        strong_readable = [factor_labels.get(f, f) for f in strongest]
        return InsightMessage(
            category="general",
            message=(
                f"Viral score is low ({score:.0f}/100) but {', '.join(strong_readable)} are solid — "
                "fix the weakest factors to unlock significantly better reach."
            ),
            evidence=f"Classification: {classification}. Score: {score:.0f}/100.",
            importance="high",
        )
    return None


# ── Main generator ────────────────────────────────────────────────────────────

def generate(
    platform: str,
    channel_id: str,
    retention:    Optional[Dict[str, Any]] = None,
    snapshot:     Optional[Dict[str, Any]] = None,
    viral:        Optional[Dict[str, Any]] = None,
    trend:        Optional[Dict[str, Any]] = None,
    avg_duration: float = 0.0,
    top_bucket:   Optional[str] = None,
) -> List[InsightMessage]:
    """
    Generate a ranked list of creator-friendly insights from analytics context.

    All arguments are optional — pass what is available.
    Returns insights sorted by importance (high → medium → low).
    """
    insights: List[InsightMessage] = []

    if retention:
        msg = _hook_insight(retention)
        if msg:
            insights.append(msg)
        msg = _retention_insight(retention)
        if msg:
            insights.append(msg)

    if snapshot:
        msg = _engagement_insight(snapshot, platform)
        if msg:
            insights.append(msg)

    if viral:
        msg = _viral_score_insight(viral)
        if msg:
            insights.append(msg)

    if trend:
        msg = _trend_insight(trend)
        if msg:
            insights.append(msg)

    if avg_duration > 0 or top_bucket:
        msg = _duration_insight(avg_duration, platform, top_bucket)
        if msg:
            insights.append(msg)

    _order = {"high": 0, "medium": 1, "low": 2}
    insights.sort(key=lambda i: _order.get(i.importance, 9))

    logger.info(
        "[InsightGenerator] channel=%s platform=%s insights=%d",
        channel_id, platform, len(insights),
    )
    return insights
