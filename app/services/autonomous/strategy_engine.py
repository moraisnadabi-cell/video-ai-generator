"""
Strategy Engine.

Analyses long-term performance data to produce a strategic report with
health classification, winning/declining formats, and growth opportunities.

All functions are pure — no DB access.

Input:
  video_performances: [{viral_score, classification, title, published_at, hook_type,
                        duration_seconds, completion_rate, engagement_rate, views}]
  channel_snapshots:  [{views, engagement_rate, completion_rate, collected_at}]
"""
from __future__ import annotations
import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_HEALTH_THRESHOLDS = {
    "strong":   75.0,
    "growing":  60.0,
    "stable":   45.0,
    "at_risk":  30.0,
}

_PLATFORM_BENCH: Dict[str, Dict[str, float]] = {
    "youtube": {"eng_low": 1.0, "eng_high": 4.0, "comp_low": 30.0, "comp_high": 55.0},
    "tiktok":  {"eng_low": 3.0, "eng_high": 10.0, "comp_low": 40.0, "comp_high": 75.0},
}


@dataclass
class GrowthOpportunity:
    type:        str
    title:       str
    description: str
    impact:      str
    confidence:  float

    def to_dict(self) -> Dict[str, Any]:
        return {"type": self.type, "title": self.title, "description": self.description,
                "impact": self.impact, "confidence": self.confidence}


@dataclass
class StrategyReport:
    overall_health:       str
    health_score:         float
    winning_formats:      List[str]
    declining_formats:    List[str]
    strategic_priorities: List[str]
    growth_opportunities: List[GrowthOpportunity]
    content_risks:        List[Dict[str, Any]]
    confidence:           float
    analysis_period_days: float
    insights:             List[str]


def _safe_mean(vals: List[float]) -> float:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else 0.0


def _linear_slope(values: List[float]) -> float:
    """Simple slope of a series (change per step)."""
    n = len(values)
    if n < 2:
        return 0.0
    xs = list(range(n))
    mx = sum(xs) / n
    my = sum(values) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, values))
    den = sum((x - mx) ** 2 for x in xs)
    return num / den if den else 0.0


def analyse(
    video_performances: List[Dict[str, Any]],
    channel_snapshots: List[Dict[str, Any]],
    platform: str,
    channel_id: str,
) -> StrategyReport:
    p = platform.lower()
    bench = _PLATFORM_BENCH.get(p, _PLATFORM_BENCH["youtube"])
    now = datetime.now(timezone.utc)
    insights: List[str] = []

    if not video_performances:
        return StrategyReport(
            overall_health="insufficient_data", health_score=0.0,
            winning_formats=[], declining_formats=[], strategic_priorities=[],
            growth_opportunities=[], content_risks=[],
            confidence=0.0, analysis_period_days=0.0,
            insights=["No video performance data available for strategy analysis."],
        )

    # ── Analysis period ───────────────────────────────────────────────────────
    dates = [v["published_at"] for v in video_performances if v.get("published_at")]
    span_days = 0.0
    if len(dates) >= 2:
        dates_sorted = sorted(dates)
        span_days = (dates_sorted[-1] - dates_sorted[0]).total_seconds() / 86400

    # ── Viral score stats ─────────────────────────────────────────────────────
    scores = [float(v.get("viral_score", 0)) for v in video_performances if v.get("viral_score")]
    avg_score = _safe_mean(scores)
    score_slope = _linear_slope(scores) if len(scores) >= 3 else 0.0

    # ── Completion / engagement ───────────────────────────────────────────────
    completions  = [float(v.get("completion_rate", 0)) for v in video_performances if v.get("completion_rate")]
    engagements  = [float(v.get("engagement_rate", 0)) for v in video_performances if v.get("engagement_rate")]
    avg_comp = _safe_mean(completions)
    avg_eng  = _safe_mean(engagements)

    # ── Hook type performance ─────────────────────────────────────────────────
    hook_scores: Dict[str, List[float]] = defaultdict(list)
    for v in video_performances:
        ht = v.get("hook_type", "unknown")
        vs = v.get("viral_score")
        if vs:
            hook_scores[ht].append(float(vs))

    hook_avgs = {ht: _safe_mean(vals) for ht, vals in hook_scores.items() if len(vals) >= 2}
    sorted_hooks = sorted(hook_avgs, key=hook_avgs.get, reverse=True)  # type: ignore[arg-type]
    winning_formats  = [h for h in sorted_hooks[:2] if hook_avgs.get(h, 0) >= 55]
    declining_formats = [h for h in sorted_hooks if hook_avgs.get(h, 0) < 35]

    # ── Health score ──────────────────────────────────────────────────────────
    score_component = min(1.0, avg_score / 100) * 40
    comp_component  = min(1.0, max(0.0, (avg_comp - bench["comp_low"]) /
                                  max(bench["comp_high"] - bench["comp_low"], 1))) * 30
    eng_component   = min(1.0, max(0.0, (avg_eng - bench["eng_low"]) /
                                  max(bench["eng_high"] - bench["eng_low"], 1))) * 20
    trend_component = min(10.0, max(0.0, (score_slope + 1) * 5))
    health_score = round(score_component + comp_component + eng_component + trend_component, 1)

    if health_score >= _HEALTH_THRESHOLDS["strong"]:
        overall_health = "strong"
    elif health_score >= _HEALTH_THRESHOLDS["growing"]:
        overall_health = "growing"
    elif health_score >= _HEALTH_THRESHOLDS["stable"]:
        overall_health = "stable"
    elif health_score >= _HEALTH_THRESHOLDS["at_risk"]:
        overall_health = "at_risk"
    else:
        overall_health = "declining"

    # ── Growth opportunities ──────────────────────────────────────────────────
    opportunities: List[GrowthOpportunity] = []

    if winning_formats:
        opportunities.append(GrowthOpportunity(
            type="format_double_down",
            title=f"Double down on '{winning_formats[0]}' hook style",
            description=(
                f"'{winning_formats[0]}' hooks average {hook_avgs.get(winning_formats[0], 0):.0f}/100 viral score. "
                "Increase the frequency of this format in your next 5 uploads."
            ),
            impact="high", confidence=min(0.90, 0.60 + len(hook_scores.get(winning_formats[0], [])) * 0.05),
        ))

    if score_slope > 0.5:
        opportunities.append(GrowthOpportunity(
            type="momentum",
            title="Channel is gaining momentum — accelerate output",
            description=f"Viral scores are trending upward (+{score_slope:.1f}/video). "
                        "Increase posting frequency while quality is high.",
            impact="high", confidence=0.80,
        ))
    elif score_slope < -0.5:
        opportunities.append(GrowthOpportunity(
            type="pivot",
            title="Performance declining — strategic pivot needed",
            description=f"Viral scores are trending downward ({score_slope:.1f}/video). "
                        "Experiment with a new hook style or content format.",
            impact="high", confidence=0.85,
        ))

    if avg_comp > bench["comp_high"]:
        opportunities.append(GrowthOpportunity(
            type="completion_leverage",
            title="High completion rate — promote these videos actively",
            description=f"Average completion {avg_comp:.1f}% exceeds {p} benchmark ({bench['comp_high']}%). "
                        "Boost top-completion videos with cross-posting or paid promotion.",
            impact="medium", confidence=0.75,
        ))

    # ── Content risks ─────────────────────────────────────────────────────────
    risks: List[Dict[str, Any]] = []
    if declining_formats:
        risks.append({
            "type": "declining_format",
            "description": f"Hook style(s) underperforming: {', '.join(declining_formats)}.",
            "severity": "medium",
        })
    if len(video_performances) < 5:
        risks.append({
            "type": "small_sample",
            "description": "Fewer than 5 videos analysed — conclusions will improve with more data.",
            "severity": "low",
        })
    if avg_eng < bench["eng_low"]:
        risks.append({
            "type": "low_engagement",
            "description": f"Engagement rate ({avg_eng:.2f}%) is below {p} minimum ({bench['eng_low']}%).",
            "severity": "high",
        })

    # ── Strategic priorities ──────────────────────────────────────────────────
    priorities: List[str] = []
    if overall_health in ("at_risk", "declining"):
        priorities.append("1. Immediate format experiment — test a new hook style this week")
        priorities.append("2. Review last 3 videos for common drop-off patterns")
    elif overall_health == "growing":
        priorities.append("1. Increase posting frequency to capitalise on momentum")
        priorities.append("2. Replicate winning format across more topics")
    else:
        priorities.append("1. Sustain current quality — consistency is the priority")
        priorities.append("2. Experiment with one new format per month")

    if avg_eng < bench["eng_low"]:
        priorities.append("3. Add explicit engagement prompts in every video")

    # ── Insights ──────────────────────────────────────────────────────────────
    insights.append(f"Channel health: {overall_health} (score {health_score:.0f}/100).")
    if winning_formats:
        insights.append(f"Best-performing hook style: {winning_formats[0]} ({hook_avgs.get(winning_formats[0], 0):.0f}/100 avg viral score).")
    if span_days > 0:
        insights.append(f"Analysis covers {span_days:.0f} days and {len(video_performances)} video(s).")
    if score_slope > 0:
        insights.append("Viral scores are trending upward.")
    elif score_slope < 0:
        insights.append("Viral scores are trending downward — monitor closely.")

    confidence = min(0.95, 0.40 + len(video_performances) * 0.03)

    logger.info(
        "[StrategyEngine] channel=%s platform=%s health=%s score=%.1f vids=%d",
        channel_id, p, overall_health, health_score, len(video_performances),
    )

    return StrategyReport(
        overall_health=overall_health,
        health_score=health_score,
        winning_formats=winning_formats,
        declining_formats=declining_formats,
        strategic_priorities=priorities,
        growth_opportunities=opportunities,
        content_risks=risks,
        confidence=confidence,
        analysis_period_days=round(span_days, 1),
        insights=insights,
    )
