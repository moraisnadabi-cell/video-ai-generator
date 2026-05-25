"""
Consensus Engine.

Aggregates outputs from all specialized agents:
  - groups recommendations by vote_dimension
  - detects conflicts (agents disagree on same dimension)
  - resolves conflicts by confidence weighting
  - ranks top recommendations
  - computes agreement score and strategic direction

Pure function — no DB access.
"""
from __future__ import annotations
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.services.agents.base_agent import AgentOutput, AgentRecommendation

logger = logging.getLogger(__name__)

_PRIORITY_SCORE = {"high": 3, "medium": 2, "low": 1, "none": 0}


@dataclass
class ConflictRecord:
    dimension:             str
    agents_in_conflict:    List[str]
    competing_values:      Dict[str, str]   # {agent_name: vote_value}
    resolution:            str              # the winning vote_value
    resolution_confidence: float
    description:           str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dimension":             self.dimension,
            "agents_in_conflict":    self.agents_in_conflict,
            "competing_values":      self.competing_values,
            "resolution":            self.resolution,
            "resolution_confidence": self.resolution_confidence,
            "description":           self.description,
        }


@dataclass
class VoteRecord:
    dimension:            str
    votes:                Dict[str, str]   # {agent_name: vote_value}
    consensus_winner:     str
    consensus_confidence: float
    agreement:            bool             # True if all voting agents agree

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dimension":            self.dimension,
            "votes":                self.votes,
            "consensus_winner":     self.consensus_winner,
            "consensus_confidence": self.consensus_confidence,
            "agreement":            self.agreement,
        }


@dataclass
class ConsensusResult:
    top_recommendations:   List[AgentRecommendation]
    conflicts:             List[ConflictRecord]
    strategy_votes:        List[VoteRecord]
    consensus_confidence:  float
    strategic_direction:   str   # accelerate | maintain | stabilize | pivot
    priority_actions:      List[str]
    agent_agreement_score: float
    agents_ran:            List[str]
    insights:              List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "top_recommendations":   [r.to_dict() for r in self.top_recommendations],
            "conflicts":             [c.to_dict() for c in self.conflicts],
            "strategy_votes":        [v.to_dict() for v in self.strategy_votes],
            "consensus_confidence":  self.consensus_confidence,
            "strategic_direction":   self.strategic_direction,
            "priority_actions":      self.priority_actions,
            "agent_agreement_score": self.agent_agreement_score,
            "agents_ran":            self.agents_ran,
            "insights":              self.insights,
        }


def _weighted_winner(
    votes: Dict[str, Tuple[str, float]]
) -> Tuple[str, float]:
    """
    votes: {agent_name: (vote_value, confidence)}
    Returns (winning_value, weighted_confidence).
    """
    value_scores: Dict[str, float] = defaultdict(float)
    for agent, (value, conf) in votes.items():
        value_scores[value] += conf

    winner_value = max(value_scores, key=value_scores.__getitem__)
    total_conf   = sum(value_scores.values())
    winner_conf  = value_scores[winner_value] / max(total_conf, 0.01)
    return winner_value, round(winner_conf, 3)


def _strategic_direction(outputs: List[AgentOutput]) -> str:
    """Derive strategic direction from StrategyAgent output, with fallback."""
    for out in outputs:
        if out.agent_type == "strategy":
            direction = out.metadata.get("direction")
            if direction:
                return direction
    # Fallback: infer from overall priority distribution
    high_count = sum(1 for o in outputs if o.priority == "high")
    if high_count >= 3:
        return "stabilize"
    if high_count >= 1:
        return "maintain"
    return "maintain"


def aggregate(outputs: List[AgentOutput]) -> ConsensusResult:
    if not outputs:
        return ConsensusResult(
            top_recommendations=[], conflicts=[], strategy_votes=[],
            consensus_confidence=0.0, strategic_direction="maintain",
            priority_actions=["Run analysis to get recommendations."],
            agent_agreement_score=0.0,
            agents_ran=[],
            insights=["No agent outputs to aggregate."],
        )

    agents_ran = [o.agent_name for o in outputs]

    # ── Collect all recommendations ───────────────────────────────────────────
    all_recs: List[AgentRecommendation] = []
    for out in outputs:
        all_recs.extend(out.recommendations)

    # ── Group votes by dimension ──────────────────────────────────────────────
    # dim → {agent_name: (vote_value, confidence)}
    dim_votes: Dict[str, Dict[str, Tuple[str, float]]] = defaultdict(dict)
    for rec in all_recs:
        if rec.vote_dimension and rec.vote_value:
            dim_votes[rec.vote_dimension][rec.agent_name] = (rec.vote_value, rec.confidence)

    # ── Compute vote records + detect conflicts ───────────────────────────────
    vote_records:     List[VoteRecord]     = []
    conflict_records: List[ConflictRecord] = []
    agreements = []

    for dim, agent_votes in dim_votes.items():
        values = {agent: val for agent, (val, _) in agent_votes.items()}
        unique_values = set(values.values())
        all_agree = len(unique_values) == 1

        winner_val, winner_conf = _weighted_winner(agent_votes)

        vote_records.append(VoteRecord(
            dimension=dim,
            votes=values,
            consensus_winner=winner_val,
            consensus_confidence=winner_conf,
            agreement=all_agree,
        ))

        agreements.append(all_agree)

        if not all_agree:
            competing = {a: v for a, v in values.items()}
            losing    = [a for a, v in values.items() if v != winner_val]
            losing_vals = {a: v for a, v in values.items() if v != winner_val}
            conflict_records.append(ConflictRecord(
                dimension=dim,
                agents_in_conflict=[a for a in competing if competing[a] != winner_val] +
                                   [a for a in competing if competing[a] == winner_val][:1],
                competing_values=competing,
                resolution=winner_val,
                resolution_confidence=winner_conf,
                description=(
                    f"Agents disagree on '{dim}': "
                    + ", ".join(f"{a}→'{v}'" for a, v in competing.items())
                    + f". Resolved to '{winner_val}' (confidence {winner_conf:.2f})."
                ),
            ))

    # ── Top recommendations (dedup by action, ranked by confidence × priority) ─
    seen_actions: set = set()
    ranked: List[AgentRecommendation] = []
    for rec in sorted(
        all_recs,
        key=lambda r: (r.confidence * _PRIORITY_SCORE.get(r.priority, 1)),
        reverse=True,
    ):
        key = rec.action[:60]
        if key not in seen_actions:
            seen_actions.add(key)
            ranked.append(rec)
        if len(ranked) >= 8:
            break

    # ── Priority actions (top 5 human-readable) ────────────────────────────────
    priority_actions = [r.action for r in ranked[:5]]

    # ── Agreement score ────────────────────────────────────────────────────────
    agreement_score = round(sum(agreements) / max(len(agreements), 1), 2)

    # ── Consensus confidence ───────────────────────────────────────────────────
    all_confs = [o.confidence for o in outputs if o.confidence > 0]
    consensus_conf = round(sum(all_confs) / max(len(all_confs), 1) * agreement_score, 3)

    # ── Insights ───────────────────────────────────────────────────────────────
    insights: List[str] = [
        f"{len(agents_ran)} agents analyzed the channel. "
        f"Agreement score: {agreement_score*100:.0f}%.",
    ]
    if conflict_records:
        insights.append(
            f"{len(conflict_records)} conflict(s) detected and resolved: "
            + ", ".join(c.dimension for c in conflict_records[:3]) + "."
        )
    if ranked:
        insights.append(f"Top priority: {ranked[0].action}")

    direction = _strategic_direction(outputs)

    logger.info(
        "[ConsensusEngine] agents=%d recs=%d conflicts=%d agreement=%.2f direction=%s",
        len(agents_ran), len(all_recs), len(conflict_records), agreement_score, direction,
    )

    return ConsensusResult(
        top_recommendations=ranked,
        conflicts=conflict_records,
        strategy_votes=vote_records,
        consensus_confidence=consensus_conf,
        strategic_direction=direction,
        priority_actions=priority_actions,
        agent_agreement_score=agreement_score,
        agents_ran=agents_ran,
        insights=insights,
    )
