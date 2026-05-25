"""
CTA Agent.

Specialization: CTA placement analysis, drop-off detection in the CTA zone,
and engagement-completion correlation.
Pure function — no DB access.
"""
from __future__ import annotations
import logging
from typing import Any, Dict, List, Optional

from app.services.agents.base_agent import AgentOutput, AgentRecommendation, OrchestrationContext

logger = logging.getLogger(__name__)

_AGENT_NAME = "CTAAgent"
_AGENT_TYPE = "cta"

_CTA_ZONE_START = 0.70   # CTA zone is 70–90% of video
_CTA_ZONE_END   = 0.90
_DROP_THRESHOLD = 20.0   # >20% drop in CTA zone = CTA-related exit


def _safe_mean(vals: List[float]) -> float:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else 0.0


def _cta_zone_analysis(curves: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not curves:
        return None
    sorted_pts = sorted(curves, key=lambda p: p["second"])
    max_sec    = sorted_pts[-1]["second"]
    if max_sec < 10:
        return None

    def _at_pct(pct: float) -> Optional[float]:
        target  = int(max_sec * pct)
        nearest = min(sorted_pts, key=lambda p: abs(p["second"] - target))
        return nearest.get("pct")

    before_cta = _at_pct(_CTA_ZONE_START)
    after_cta  = _at_pct(_CTA_ZONE_END)

    if before_cta is None or after_cta is None:
        return None

    cta_drop     = max(0.0, before_cta - after_cta)
    late_exit    = cta_drop > _DROP_THRESHOLD
    entry_pct    = before_cta

    # Find the point of steepest drop within CTA zone
    cta_start_sec = int(max_sec * _CTA_ZONE_START)
    cta_end_sec   = int(max_sec * _CTA_ZONE_END)
    cta_pts = [p for p in sorted_pts if cta_start_sec <= p["second"] <= cta_end_sec]

    steepest_pct = None
    if len(cta_pts) >= 2:
        max_drop = 0.0
        for i in range(1, len(cta_pts)):
            drop = cta_pts[i - 1].get("pct", 0) - cta_pts[i].get("pct", 0)
            if drop > max_drop:
                max_drop = drop
                steepest_pct = cta_pts[i]["second"] / max_sec

    return {
        "cta_entry_pct":   round(entry_pct, 1),
        "cta_drop":        round(cta_drop, 1),
        "late_exit":       late_exit,
        "steepest_pct":    round(steepest_pct, 2) if steepest_pct else None,
    }


def run(ctx: OrchestrationContext) -> AgentOutput:
    ret_data = ctx.retention_data
    profile  = ctx.channel_profile
    videos   = ctx.video_performances
    platform = ctx.platform

    current_cta = float(profile.get("cta_timing_pct", 0.82) or 0.82)

    bench_eng = {"youtube": (1.0, 4.0), "tiktok": (3.0, 10.0)}
    eng_lo, eng_hi = bench_eng.get(platform.lower(), (1.0, 4.0))
    avg_eng = _safe_mean([float(v.get("engagement_rate", 0)) for v in videos if v.get("engagement_rate")])
    avg_comp = _safe_mean([float(v.get("completion_rate", 0)) for v in videos if v.get("completion_rate")])

    cta_analyses = []
    for rd in ret_data:
        analysis = _cta_zone_analysis(rd.get("curves", []))
        if analysis:
            cta_analyses.append(analysis)

    observations: List[str] = []
    recs: List[AgentRecommendation] = []

    if not cta_analyses and not videos:
        return AgentOutput(
            agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
            observations=["Insufficient data for CTA analysis."],
            recommendations=[], confidence=0.0, priority="none",
        )

    observations.append(
        f"Current CTA placement: {current_cta*100:.0f}% mark. "
        f"Avg engagement: {avg_eng:.2f}% (benchmark min {eng_lo}%)."
    )

    late_exits = sum(1 for a in cta_analyses if a.get("late_exit"))
    if cta_analyses:
        avg_cta_drop = _safe_mean([a["cta_drop"] for a in cta_analyses])
        observations.append(
            f"CTA-zone drop: {avg_cta_drop:.1f}% avg across {len(cta_analyses)} video(s). "
            f"{late_exits}/{len(cta_analyses)} show late-exit pattern."
        )

    # Low engagement → CTA isn't working well
    if avg_eng < eng_lo:
        # Recommend earlier CTA
        new_cta = round(max(0.60, current_cta - 0.10), 2)
        recs.append(AgentRecommendation(
            category="cta",
            action=f"Move CTA earlier to {new_cta*100:.0f}% — engagement is below platform minimum.",
            rationale=f"Engagement {avg_eng:.2f}% < benchmark {eng_lo}%. "
                      f"Earlier CTA captures more active viewers.",
            confidence=0.74,
            priority="high",
            vote_dimension="cta_timing",
            vote_value=str(new_cta),
            evidence={"avg_engagement": avg_eng, "current_cta": current_cta, "new_cta": new_cta},
        ))
    elif late_exits and late_exits >= len(cta_analyses) * 0.5:
        # Late exits detected in majority of videos
        steepest_values = [a["steepest_pct"] for a in cta_analyses if a.get("steepest_pct")]
        if steepest_values:
            optimal = round(max(0.60, _safe_mean(steepest_values) - 0.05), 2)
        else:
            optimal = round(max(0.60, current_cta - 0.08), 2)
        recs.append(AgentRecommendation(
            category="cta",
            action=f"Shift CTA to {optimal*100:.0f}% — viewers are leaving before seeing it.",
            rationale=f"{late_exits}/{len(cta_analyses)} videos show late-exit pattern in CTA zone.",
            confidence=0.78,
            priority="high",
            vote_dimension="cta_timing",
            vote_value=str(optimal),
            evidence={"late_exits": late_exits, "current_cta": current_cta, "optimal_cta": optimal},
        ))
    elif avg_eng > eng_hi * 0.8:
        observations.append("CTA placement is performing well — engagement is near platform benchmark.")
        recs.append(AgentRecommendation(
            category="cta",
            action=f"Maintain CTA at {current_cta*100:.0f}% — engagement is healthy.",
            rationale=f"Engagement {avg_eng:.2f}% is near the platform target ({eng_hi}%).",
            confidence=0.70,
            priority="low",
            vote_dimension="cta_timing",
            vote_value=str(current_cta),
            evidence={"avg_engagement": avg_eng},
        ))

    confidence = min(0.88, 0.40 + len(cta_analyses) * 0.05 + len(videos) * 0.01)
    priority   = "high" if avg_eng < eng_lo or late_exits >= 2 else "medium"

    logger.info("[CTAAgent] channel=%s late_exits=%d avg_eng=%.2f",
                ctx.channel_id, late_exits, avg_eng)

    return AgentOutput(
        agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
        observations=observations, recommendations=recs,
        confidence=confidence, priority=priority,
        metadata={"avg_engagement": avg_eng, "late_exit_count": late_exits,
                  "current_cta_pct": current_cta},
    )
