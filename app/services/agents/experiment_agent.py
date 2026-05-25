"""
Experiment Agent.

Specialization: evaluates active experiments, detects statistically meaningful
outcomes, recommends next experiments, avoids redundant testing.
Pure function — no DB access.
"""
from __future__ import annotations
import logging
from collections import defaultdict
from typing import Any, Dict, List, Set

from app.services.agents.base_agent import AgentOutput, AgentRecommendation, OrchestrationContext

logger = logging.getLogger(__name__)

_AGENT_NAME = "ExperimentAgent"
_AGENT_TYPE = "experiment"

_READY_STATUSES    = {"active", "analyzing", "completed"}
_MIN_CONFIDENCE    = 0.65
_ALL_EXP_TYPES     = ["hook_style", "pacing", "cta_timing", "multi_dimension"]


def _already_tested(experiments: List[Dict[str, Any]]) -> Set[str]:
    return {e.get("experiment_type", "") for e in experiments}


def _has_winner(exp: Dict[str, Any]) -> bool:
    return bool(exp.get("winner_variant_tag") and exp.get("winner_confidence", 0) >= _MIN_CONFIDENCE)


def run(ctx: OrchestrationContext) -> AgentOutput:
    experiments = ctx.active_experiments
    videos      = ctx.video_performances

    observations: List[str] = []
    recs: List[AgentRecommendation] = []

    if not experiments:
        observations.append("No active experiments. Creating a new experiment is recommended.")
        # Suggest what to experiment with based on video data
        if videos:
            recs.append(AgentRecommendation(
                category="experiment",
                action="Create a hook_style A/B experiment with 3 variants.",
                rationale="No experiments running — systematic testing is the fastest way to find winning formats.",
                confidence=0.72,
                priority="medium",
                vote_dimension="experiment_priority",
                vote_value="hook_style",
                evidence={"n_experiments": 0, "n_videos": len(videos)},
            ))
        return AgentOutput(
            agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
            observations=observations, recommendations=recs,
            confidence=0.60, priority="medium",
            metadata={"n_experiments": 0},
        )

    active   = [e for e in experiments if e.get("status") in _READY_STATUSES]
    with_win = [e for e in active if _has_winner(e)]
    pending  = [e for e in active if not _has_winner(e) and e.get("status") != "completed"]
    tested_types = _already_tested(experiments)

    observations.append(
        f"{len(experiments)} experiment(s) total. "
        f"{len(with_win)} with conclusive winner, {len(pending)} awaiting data."
    )

    # Experiments with conclusive winners — recommend promotion
    for exp in with_win[:2]:
        if not exp.get("approved", False) and exp.get("requires_approval", True):
            recs.append(AgentRecommendation(
                category="experiment",
                action=(
                    f"Approve experiment '{exp.get('topic', '')}' "
                    f"(winner: '{exp.get('winner_variant_tag')}', "
                    f"confidence {exp.get('winner_confidence', 0)*100:.0f}%) "
                    "for pattern promotion."
                ),
                rationale="This experiment has a statistically meaningful winner pending human approval.",
                confidence=float(exp.get("winner_confidence", 0.65)),
                priority="high",
                vote_dimension="experiment_priority",
                vote_value="approve_winner",
                evidence={"experiment_id": exp.get("id"), "winner": exp.get("winner_variant_tag")},
            ))
            observations.append(
                f"Experiment on '{exp.get('topic', '')}' awaiting approval — winner is '{exp.get('winner_variant_tag')}'."
            )

    # Suggest untested experiment types
    untested = [t for t in _ALL_EXP_TYPES if t not in tested_types]
    if untested:
        next_type = untested[0]
        recs.append(AgentRecommendation(
            category="experiment",
            action=f"Start a '{next_type}' experiment — this dimension has never been tested.",
            rationale=f"Untested dimensions: {', '.join(untested)}. Systematic coverage builds the most complete adaptive profile.",
            confidence=0.65,
            priority="medium",
            vote_dimension="experiment_priority",
            vote_value=next_type,
            evidence={"untested_types": untested, "tested_types": list(tested_types)},
        ))

    # Too many pending experiments → flag
    if len(pending) >= 3:
        observations.append(
            f"Warning: {len(pending)} experiments awaiting data. "
            "Publish variant scripts before creating more experiments."
        )

    confidence = min(0.85, 0.50 + len(experiments) * 0.05)
    priority   = "high" if with_win else ("medium" if untested else "low")

    logger.info("[ExperimentAgent] channel=%s experiments=%d with_winner=%d",
                ctx.channel_id, len(experiments), len(with_win))

    return AgentOutput(
        agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
        observations=observations, recommendations=recs,
        confidence=confidence, priority=priority,
        metadata={
            "n_experiments":    len(experiments),
            "n_with_winner":    len(with_win),
            "n_pending":        len(pending),
            "tested_types":     list(tested_types),
            "untested_types":   untested,
        },
    )
