"""
Retention Agent.

Specialization: retention curve analysis, abandonment zone detection,
pacing instability, intro compression opportunities.
Pure function — no DB access.
"""
from __future__ import annotations
import logging
from typing import Any, Dict, List, Optional

from app.services.agents.base_agent import AgentOutput, AgentRecommendation, OrchestrationContext

logger = logging.getLogger(__name__)

_AGENT_NAME = "RetentionAgent"
_AGENT_TYPE = "retention"
_INTRO_SECONDS  = 15   # first N seconds = intro zone
_INTRO_DROP_THRESHOLD = 25.0   # >25% drop in intro → compression needed
_PACING_INSTABILITY_THRESHOLD = 15.0  # std dev of segment drops > this = unstable


def _safe_mean(vals: List[float]) -> float:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else 0.0


def _std_dev(vals: List[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = _safe_mean(vals)
    return (sum((x - m) ** 2 for x in vals) / len(vals)) ** 0.5


def _analyze_curve(curves: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Extract key retention metrics from a single video's curve data."""
    if not curves:
        return {}
    sorted_pts = sorted(curves, key=lambda p: p["second"])
    if not sorted_pts:
        return {}

    max_sec = sorted_pts[-1]["second"]

    def _at_pct(pct: float) -> Optional[float]:
        target = int(max_sec * pct)
        nearest = min(sorted_pts, key=lambda p: abs(p["second"] - target))
        return nearest.get("pct")

    early  = _at_pct(0.10) or 100.0
    mid    = _at_pct(0.50) or 50.0
    late   = _at_pct(0.90) or 30.0

    intro_drop = max(0.0, 100.0 - early)

    # Per-segment drops (10 equal segments)
    segment_drops: List[float] = []
    prev_pct = 100.0
    for i in range(1, 11):
        pct_val = _at_pct(i / 10)
        if pct_val is not None:
            drop = max(0.0, prev_pct - pct_val)
            segment_drops.append(drop)
            prev_pct = pct_val

    biggest_drop_segment = segment_drops.index(max(segment_drops)) if segment_drops else -1
    pacing_instability   = _std_dev(segment_drops)

    return {
        "early_retention":       round(early, 1),
        "mid_retention":         round(mid, 1),
        "late_retention":        round(late, 1),
        "intro_drop":            round(intro_drop, 1),
        "biggest_drop_segment":  biggest_drop_segment,
        "pacing_instability":    round(pacing_instability, 2),
        "segment_drops":         [round(d, 1) for d in segment_drops],
    }


def run(ctx: OrchestrationContext) -> AgentOutput:
    ret_data = ctx.retention_data
    profile  = ctx.channel_profile

    if not ret_data:
        return AgentOutput(
            agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
            observations=["No retention curve data available."],
            recommendations=[], confidence=0.0, priority="none",
        )

    all_early:     List[float] = []
    all_mid:       List[float] = []
    all_comp:      List[float] = []
    all_instab:    List[float] = []
    all_intro_drop: List[float] = []
    biggest_drops: List[int] = []

    for video in ret_data:
        curves   = video.get("curves", [])
        comp     = video.get("completion_rate")
        analysis = _analyze_curve(curves)
        if not analysis:
            continue
        all_early.append(analysis["early_retention"])
        all_mid.append(analysis["mid_retention"])
        all_instab.append(analysis["pacing_instability"])
        all_intro_drop.append(analysis["intro_drop"])
        if analysis["biggest_drop_segment"] >= 0:
            biggest_drops.append(analysis["biggest_drop_segment"])
        if comp is not None:
            all_comp.append(float(comp))

    avg_early       = _safe_mean(all_early)
    avg_comp        = _safe_mean(all_comp)
    avg_instab      = _safe_mean(all_instab)
    avg_intro_drop  = _safe_mean(all_intro_drop)

    observations: List[str] = []
    recs: List[AgentRecommendation] = []

    observations.append(
        f"Average completion rate: {avg_comp:.1f}%. "
        f"Early retention (10%): {avg_early:.1f}%."
    )

    # Intro analysis
    if avg_intro_drop > _INTRO_DROP_THRESHOLD:
        observations.append(
            f"Intro drop averaging {avg_intro_drop:.0f}% in first 10% of video — "
            "viewers leaving before the main content starts."
        )
        recs.append(AgentRecommendation(
            category="content",
            action="Compress intro — deliver core value within first 5 seconds.",
            rationale=f"Average {avg_intro_drop:.0f}% viewer loss in the intro zone.",
            confidence=0.82,
            priority="high",
            vote_dimension="intro_style",
            vote_value="direct",
            evidence={"avg_intro_drop": avg_intro_drop},
        ))

    # Most common abandonment zone
    if biggest_drops:
        from collections import Counter
        common_seg = Counter(biggest_drops).most_common(1)[0][0]
        seg_pct    = (common_seg + 0.5) * 10
        observations.append(
            f"Most common drop-off zone: ~{seg_pct:.0f}% through the video."
        )
        if common_seg <= 2:   # first 30%
            recs.append(AgentRecommendation(
                category="pacing",
                action="Front-load the value — move key insight before the 30% mark.",
                rationale=f"Most videos lose viewers around the {seg_pct:.0f}% mark.",
                confidence=0.75,
                priority="high",
                vote_dimension="pacing",
                vote_value="fast",
                evidence={"drop_zone_pct": seg_pct},
            ))

    # Pacing instability
    if avg_instab > _PACING_INSTABILITY_THRESHOLD:
        observations.append(
            f"High pacing instability (score {avg_instab:.1f}) — "
            "uneven drop-offs suggest inconsistent edit rhythm."
        )
        recs.append(AgentRecommendation(
            category="pacing",
            action="Tighten edit rhythm — aim for consistent 2–3 second scene cuts.",
            rationale=f"Instability score {avg_instab:.1f} above threshold {_PACING_INSTABILITY_THRESHOLD}.",
            confidence=0.70,
            priority="medium",
            vote_dimension="pacing",
            vote_value="medium",
            evidence={"avg_instability": avg_instab},
        ))
    elif avg_instab < 5 and avg_comp > 55:
        observations.append("Pacing is stable and completion is healthy — current rhythm is working.")

    confidence = min(0.90, 0.45 + len(ret_data) * 0.04)
    priority   = "high" if avg_intro_drop > _INTRO_DROP_THRESHOLD else (
                 "medium" if avg_comp < 40 else "low"
    )

    logger.info("[RetentionAgent] channel=%s avg_comp=%.1f avg_instab=%.1f",
                ctx.channel_id, avg_comp, avg_instab)

    return AgentOutput(
        agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
        observations=observations, recommendations=recs,
        confidence=confidence, priority=priority,
        metadata={
            "avg_completion_rate": avg_comp,
            "avg_early_retention": avg_early,
            "avg_intro_drop": avg_intro_drop,
            "avg_pacing_instability": avg_instab,
        },
    )
