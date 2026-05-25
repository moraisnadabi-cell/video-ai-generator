"""
Trend Agent.

Specialization: emerging patterns, momentum detection, rising structures.
Delegates to trend_detector and wraps in agent format.
Pure function — no DB access.
"""
from __future__ import annotations
import logging
from typing import Any, Dict, List

from app.services.agents.base_agent import AgentOutput, AgentRecommendation, OrchestrationContext
from app.services.autonomous.trend_detector import detect

logger = logging.getLogger(__name__)

_AGENT_NAME = "TrendAgent"
_AGENT_TYPE = "trend"


def run(ctx: OrchestrationContext) -> AgentOutput:
    videos   = ctx.video_performances
    platform = ctx.platform

    if len(videos) < 3:
        return AgentOutput(
            agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
            observations=["Need at least 3 videos to detect trends."],
            recommendations=[], confidence=0.0, priority="none",
        )

    result = detect(video_performances=videos, platform=platform, channel_id=ctx.channel_id)

    observations = list(result.insights)
    recs: List[AgentRecommendation] = []

    for opp in result.opportunities[:3]:   # top 3 signals
        # Map opportunity_type to vote dimensions
        if opp.opportunity_type == "hook_momentum":
            # Extract hook type from title
            hook = "curiosity"
            title = opp.title.lower()
            for h in ["question", "number", "curiosity", "urgency", "emotional",
                      "challenge", "story", "educational"]:
                if h in title:
                    hook = h
                    break
            recs.append(AgentRecommendation(
                category="hook_style",
                action=opp.recommended_action,
                rationale=opp.description,
                confidence=opp.confidence,
                priority="high" if opp.momentum_score > 0.6 else "medium",
                vote_dimension="hook_style",
                vote_value=hook,
                evidence={"opportunity_type": opp.opportunity_type,
                          "momentum_score": opp.momentum_score},
            ))
        elif opp.opportunity_type == "engagement_spike":
            recs.append(AgentRecommendation(
                category="content",
                action=opp.recommended_action,
                rationale=opp.description,
                confidence=opp.confidence,
                priority="high",
                vote_dimension="content_direction",
                vote_value="double_down",
                evidence={"momentum_score": opp.momentum_score},
            ))
        elif opp.opportunity_type in ("completion_improvement", "duration_sweet_spot"):
            recs.append(AgentRecommendation(
                category="pacing",
                action=opp.recommended_action,
                rationale=opp.description,
                confidence=opp.confidence,
                priority="medium",
                vote_dimension="pacing",
                vote_value="medium",
                evidence={"type": opp.opportunity_type,
                          "momentum_score": opp.momentum_score},
            ))

    top_conf = max((o.confidence for o in result.opportunities), default=0.0)
    priority = "high" if result.opportunities and result.opportunities[0].momentum_score > 0.6 else "medium"

    logger.info("[TrendAgent] channel=%s opportunities=%d top_signal=%s",
                ctx.channel_id, len(result.opportunities), result.top_signal)

    return AgentOutput(
        agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
        observations=observations, recommendations=recs,
        confidence=top_conf, priority=priority,
        metadata={
            "n_opportunities": len(result.opportunities),
            "top_signal": result.top_signal,
        },
    )
