"""
Base agent types shared across all specialized agents.

AgentRecommendation — one actionable item from an agent, with a vote on a dimension
AgentOutput         — full output of a single agent run
OrchestrationContext — pre-fetched data bundle passed to every agent
"""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


@dataclass
class AgentRecommendation:
    category:       str   # hook_style | pacing | cta | strategy | content | experiment | platform
    action:         str   # imperative sentence: what to do
    rationale:      str   # why, based on evidence
    confidence:     float
    priority:       str   # high | medium | low
    vote_dimension: str   # the strategic dimension this recommendation votes on
    vote_value:     str   # the specific value being voted for on that dimension
    evidence:       Dict[str, Any] = field(default_factory=dict)
    id:             str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AgentOutput:
    agent_name:      str
    agent_type:      str   # hook | retention | cta | strategy | trend | experiment | platform
    observations:    List[str]
    recommendations: List[AgentRecommendation]
    confidence:      float
    priority:        str   # high | medium | low | none (overall urgency of this agent's findings)
    metadata:        Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_name":      self.agent_name,
            "agent_type":      self.agent_type,
            "observations":    self.observations,
            "recommendations": [r.to_dict() for r in self.recommendations],
            "confidence":      self.confidence,
            "priority":        self.priority,
            "metadata":        self.metadata,
        }


@dataclass
class OrchestrationContext:
    """
    Pre-fetched data bundle passed to every agent.
    All DB access happens in the orchestrator; agents are pure functions.
    """
    channel_id:          str
    platform:            str

    # From SocialVideo + AnalyticsSnapshot + ViralScore + hook detection
    video_performances:  List[Dict[str, Any]]

    # Per-video retention curves: [{video_id, completion_rate, curves: [{second, pct}]}]
    retention_data:      List[Dict[str, Any]]

    # From AdaptiveChannelProfile
    channel_profile:     Dict[str, Any]

    # From Experiment + ExperimentVariant tables
    active_experiments:  List[Dict[str, Any]]

    # From PromotedPattern table
    promoted_patterns:   List[Dict[str, Any]]
