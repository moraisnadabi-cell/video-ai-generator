"""
Strategy Agent.

Specialization: long-term channel direction, growth phase, scaling opportunities.
Delegates to strategy_engine and wraps output in agent format.
Pure function — no DB access.
"""
from __future__ import annotations
import logging
from typing import Any, Dict, List

from app.services.agents.base_agent import AgentOutput, AgentRecommendation, OrchestrationContext
from app.services.autonomous.strategy_engine import analyse as strategy_analyse

logger = logging.getLogger(__name__)

_AGENT_NAME = "StrategyAgent"
_AGENT_TYPE = "strategy"

_DIRECTION_MAP = {
    "strong":   "accelerate",
    "growing":  "accelerate",
    "stable":   "maintain",
    "at_risk":  "stabilize",
    "declining": "pivot",
}


def run(ctx: OrchestrationContext) -> AgentOutput:
    videos   = ctx.video_performances
    platform = ctx.platform

    if not videos:
        return AgentOutput(
            agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
            observations=["No video data for strategic analysis."],
            recommendations=[], confidence=0.0, priority="none",
        )

    report = strategy_analyse(
        video_performances=videos,
        channel_snapshots=[],
        platform=platform,
        channel_id=ctx.channel_id,
    )

    observations = list(report.insights)
    recs: List[AgentRecommendation] = []

    direction = _DIRECTION_MAP.get(report.overall_health, "maintain")

    # Content direction vote
    if report.overall_health in ("strong", "growing"):
        content_dir = "double_down"
        action = "Double down on winning formats — accelerate output volume."
        rationale = f"Channel is {report.overall_health} (score {report.health_score:.0f}/100)."
        prio = "high" if report.overall_health == "growing" else "medium"
    elif report.overall_health in ("at_risk", "declining"):
        content_dir = "pivot"
        action = "Pivot content strategy — test new formats immediately."
        rationale = f"Channel is {report.overall_health} (score {report.health_score:.0f}/100)."
        prio = "high"
    else:
        content_dir = "diversify"
        action = "Maintain consistency and introduce one new format experiment monthly."
        rationale = f"Channel is stable (score {report.health_score:.0f}/100)."
        prio = "low"

    recs.append(AgentRecommendation(
        category="strategy",
        action=action,
        rationale=rationale,
        confidence=report.confidence,
        priority=prio,
        vote_dimension="content_direction",
        vote_value=content_dir,
        evidence={"overall_health": report.overall_health, "health_score": report.health_score},
    ))

    # Posting frequency vote
    freq_map = {
        "strong":    "increase",
        "growing":   "increase",
        "stable":    "maintain",
        "at_risk":   "reduce",
        "declining": "reduce",
    }
    freq = freq_map.get(report.overall_health, "maintain")
    recs.append(AgentRecommendation(
        category="strategy",
        action=f"Posting frequency: {freq}.",
        rationale=f"Health '{report.overall_health}' → {freq} posting cadence.",
        confidence=report.confidence * 0.9,
        priority=prio,
        vote_dimension="posting_frequency",
        vote_value=freq,
        evidence={"health": report.overall_health},
    ))

    # Growth opportunities → add as observations
    for opp in report.growth_opportunities:
        observations.append(f"Opportunity: {opp.title}.")

    logger.info("[StrategyAgent] channel=%s health=%s direction=%s",
                ctx.channel_id, report.overall_health, direction)

    return AgentOutput(
        agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
        observations=observations[:6], recommendations=recs,
        confidence=report.confidence,
        priority="high" if report.overall_health in ("at_risk", "declining") else "medium",
        metadata={
            "overall_health": report.overall_health,
            "health_score":   report.health_score,
            "direction":      direction,
            "winning_formats": report.winning_formats,
            "declining_formats": report.declining_formats,
        },
    )
