from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class AgentRecommendationOut(BaseModel):
    id:             str
    category:       str
    action:         str
    rationale:      str
    confidence:     float
    priority:       str
    vote_dimension: str
    vote_value:     str
    evidence:       Dict[str, Any]


class AgentOutputOut(BaseModel):
    agent_name:      str
    agent_type:      str
    observations:    List[str]
    recommendations: List[AgentRecommendationOut]
    confidence:      float
    priority:        str


class ConflictOut(BaseModel):
    dimension:             str
    agents_in_conflict:    List[str]
    competing_values:      Dict[str, str]    # {agent_name: vote_value}
    resolution:            str
    resolution_confidence: float
    description:           str


class VoteOut(BaseModel):
    dimension:           str
    votes:               Dict[str, str]   # {agent_name: vote_value}
    consensus_winner:    str
    consensus_confidence: float
    agreement:           bool             # True if all voting agents agree


class ConsensusOut(BaseModel):
    channel_id:           str
    platform:             str
    analysis_run_id:      str
    top_recommendations:  List[AgentRecommendationOut]
    conflicts:            List[ConflictOut]
    strategy_votes:       List[VoteOut]
    consensus_confidence: float
    strategic_direction:  str   # accelerate | maintain | stabilize | pivot
    priority_actions:     List[str]
    agent_agreement_score: float
    agents_ran:           List[str]
    insights:             List[str]
    generated_at:         datetime


class ObservationsOut(BaseModel):
    channel_id:       str
    platform:         str
    analysis_run_id:  Optional[str]
    agent_outputs:    List[AgentOutputOut]
    generated_at:     datetime


class StrategyVotesOut(BaseModel):
    channel_id:      str
    platform:        str
    analysis_run_id: Optional[str]
    votes:           List[VoteOut]
    generated_at:    datetime


class ConflictsOut(BaseModel):
    channel_id:      str
    platform:        str
    analysis_run_id: Optional[str]
    total:           int
    conflicts:       List[ConflictOut]
    generated_at:    datetime


class RunAnalysisRequest(BaseModel):
    pass   # reserved for future depth/filter params
