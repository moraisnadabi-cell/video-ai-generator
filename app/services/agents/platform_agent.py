"""
Platform Agent.

Specialization: platform benchmark comparison, adaptation recommendations,
cross-platform scaling opportunities.
Pure function — no DB access.
"""
from __future__ import annotations
import logging
from typing import Any, Dict, List

from app.services.agents.base_agent import AgentOutput, AgentRecommendation, OrchestrationContext

logger = logging.getLogger(__name__)

_AGENT_NAME = "PlatformAgent"
_AGENT_TYPE = "platform"

_BENCH: Dict[str, Dict[str, float]] = {
    "youtube": {
        "eng_min": 1.0, "eng_target": 4.0,
        "comp_min": 30.0, "comp_target": 55.0,
        "viral_target": 60.0,
        "optimal_duration": 90,
        "optimal_pacing": "medium",
        "optimal_freq": "increase",
    },
    "tiktok": {
        "eng_min": 3.0, "eng_target": 10.0,
        "comp_min": 40.0, "comp_target": 75.0,
        "viral_target": 65.0,
        "optimal_duration": 30,
        "optimal_pacing": "fast",
        "optimal_freq": "increase",
    },
}

_DEFAULT_BENCH = {
    "eng_min": 1.5, "eng_target": 5.0,
    "comp_min": 30.0, "comp_target": 60.0,
    "viral_target": 60.0,
    "optimal_duration": 60,
    "optimal_pacing": "medium",
    "optimal_freq": "maintain",
}


def _safe_mean(vals: List[float]) -> float:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else 0.0


def run(ctx: OrchestrationContext) -> AgentOutput:
    videos   = ctx.video_performances
    platform = ctx.platform.lower()
    bench    = _BENCH.get(platform, _DEFAULT_BENCH)

    if not videos:
        return AgentOutput(
            agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
            observations=["No video data for platform analysis."],
            recommendations=[], confidence=0.0, priority="none",
        )

    engs      = [float(v.get("engagement_rate", 0)) for v in videos if v.get("engagement_rate")]
    comps     = [float(v.get("completion_rate", 0)) for v in videos if v.get("completion_rate")]
    virals    = [float(v.get("viral_score", 0)) for v in videos if v.get("viral_score")]
    durations = [float(v.get("duration_seconds", 0)) for v in videos if v.get("duration_seconds")]

    avg_eng   = _safe_mean(engs)
    avg_comp  = _safe_mean(comps)
    avg_viral = _safe_mean(virals)
    avg_dur   = _safe_mean(durations)

    observations: List[str] = []
    recs: List[AgentRecommendation] = []

    # Benchmark comparison
    eng_gap  = avg_eng - bench["eng_min"]
    comp_gap = avg_comp - bench["comp_min"]

    observations.append(
        f"Platform: {platform.capitalize()}. "
        f"Engagement: {avg_eng:.2f}% (min {bench['eng_min']}%). "
        f"Completion: {avg_comp:.1f}% (min {bench['comp_min']}%)."
    )

    # Engagement below minimum
    if avg_eng < bench["eng_min"]:
        recs.append(AgentRecommendation(
            category="platform",
            action=f"Add explicit engagement hooks specific to {platform} audience expectations.",
            rationale=(
                f"Engagement {avg_eng:.2f}% below {platform} minimum {bench['eng_min']}%. "
                f"{platform.capitalize()} rewards interaction signals heavily."
            ),
            confidence=0.78,
            priority="high",
            vote_dimension="posting_frequency",
            vote_value="maintain",
            evidence={"avg_eng": avg_eng, "platform_min": bench["eng_min"]},
        ))

    # Completion below minimum
    if avg_comp < bench["comp_min"]:
        recs.append(AgentRecommendation(
            category="pacing",
            action=f"Optimize video length for {platform} — target under {bench['optimal_duration']}s.",
            rationale=(
                f"Completion {avg_comp:.1f}% below {platform} minimum {bench['comp_min']}%. "
                f"Shorter, tighter content improves completion on {platform}."
            ),
            confidence=0.75,
            priority="high",
            vote_dimension="pacing",
            vote_value=bench["optimal_pacing"],
            evidence={"avg_comp": avg_comp, "optimal_duration": bench["optimal_duration"]},
        ))

    # Duration mismatch
    if avg_dur > 0 and abs(avg_dur - bench["optimal_duration"]) > bench["optimal_duration"] * 0.5:
        direction = "shorten" if avg_dur > bench["optimal_duration"] else "lengthen"
        recs.append(AgentRecommendation(
            category="platform",
            action=(
                f"{direction.capitalize()} videos toward {bench['optimal_duration']}s "
                f"for {platform} algorithm optimization."
            ),
            rationale=(
                f"Current average {avg_dur:.0f}s vs {platform} sweet spot ~{bench['optimal_duration']}s."
            ),
            confidence=0.65,
            priority="medium",
            vote_dimension="pacing",
            vote_value=bench["optimal_pacing"],
            evidence={"avg_duration": avg_dur, "optimal_duration": bench["optimal_duration"]},
        ))

    # Cross-platform opportunity
    other = "tiktok" if platform == "youtube" else "youtube"
    if avg_viral > bench["viral_target"] * 0.9:
        observations.append(
            f"Strong viral performance ({avg_viral:.0f}/100) — top content is ready for {other} repurposing."
        )
        recs.append(AgentRecommendation(
            category="platform",
            action=f"Repurpose top-performing videos to {other} — viral metrics justify cross-posting.",
            rationale=f"Avg viral score {avg_viral:.0f}/100 exceeds {platform} target threshold.",
            confidence=0.70,
            priority="medium",
            vote_dimension="content_direction",
            vote_value="diversify",
            evidence={"avg_viral": avg_viral, "other_platform": other},
        ))

    confidence = min(0.88, 0.45 + len(videos) * 0.02)
    gap_issues = sum([avg_eng < bench["eng_min"], avg_comp < bench["comp_min"]])
    priority   = "high" if gap_issues >= 2 else ("medium" if gap_issues == 1 else "low")

    logger.info("[PlatformAgent] channel=%s platform=%s eng=%.2f comp=%.1f",
                ctx.channel_id, platform, avg_eng, avg_comp)

    return AgentOutput(
        agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
        observations=observations, recommendations=recs,
        confidence=confidence, priority=priority,
        metadata={
            "avg_engagement": avg_eng, "avg_completion": avg_comp,
            "avg_viral_score": avg_viral, "avg_duration": avg_dur,
            "platform": platform,
        },
    )
