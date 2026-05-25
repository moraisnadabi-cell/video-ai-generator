"""
Incentive Manager — Phase 16.
Manages agent incentive scores, rewards cooperative behaviour,
penalizes waste and monopolistic resource hoarding,
and applies multipliers to future allocation requests.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_REWARD_COOPERATIVE     = +0.10
_REWARD_EFFICIENT       = +0.05
_PENALTY_WASTE          = -0.08
_PENALTY_HOARD          = -0.15
_PENALTY_TIMEOUT        = -0.05
_SCORE_MIN              = 0.10
_SCORE_MAX              = 2.00
_DECAY_PER_CYCLE        = 0.01   # score slowly decays toward 1.0 each cycle


@dataclass
class AgentIncentiveState:
    agent_id:          str
    score:             float        # multiplier: >1 = rewarded, <1 = penalised
    cooperative_acts:  int
    waste_incidents:   int
    hoard_incidents:   int
    timeout_incidents: int
    last_updated:      float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id":          self.agent_id,
            "score":             round(self.score, 4),
            "cooperative_acts":  self.cooperative_acts,
            "waste_incidents":   self.waste_incidents,
            "hoard_incidents":   self.hoard_incidents,
            "timeout_incidents": self.timeout_incidents,
        }


@dataclass
class IncentiveSummary:
    summary_id: str
    agents:     List[AgentIncentiveState]
    top_agents: List[str]
    poor_agents: List[str]
    avg_score:  float
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "summary_id": self.summary_id,
            "agents":     [a.to_dict() for a in self.agents],
            "top_agents": self.top_agents,
            "poor_agents": self.poor_agents,
            "avg_score":  round(self.avg_score, 4),
            "explanation": self.explanation,
        }


class IncentiveManager:
    def __init__(self) -> None:
        self._agents: Dict[str, AgentIncentiveState] = {}
        self._lock = asyncio.Lock()

    def _get_or_create(self, agent_id: str) -> AgentIncentiveState:
        if agent_id not in self._agents:
            self._agents[agent_id] = AgentIncentiveState(
                agent_id=agent_id, score=1.0,
                cooperative_acts=0, waste_incidents=0,
                hoard_incidents=0, timeout_incidents=0,
            )
        return self._agents[agent_id]

    def _apply_delta(self, agent: AgentIncentiveState, delta: float) -> None:
        agent.score = round(min(_SCORE_MAX, max(_SCORE_MIN, agent.score + delta)), 4)
        agent.last_updated = time.time()

    async def reward_cooperative(self, agent_id: str) -> float:
        async with self._lock:
            a = self._get_or_create(agent_id)
            a.cooperative_acts += 1
            self._apply_delta(a, _REWARD_COOPERATIVE)
            logger.debug("[Incentive] reward cooperative %s → score=%.3f", agent_id, a.score)
            return a.score

    async def reward_efficient(self, agent_id: str) -> float:
        async with self._lock:
            a = self._get_or_create(agent_id)
            self._apply_delta(a, _REWARD_EFFICIENT)
            return a.score

    async def penalize_waste(self, agent_id: str) -> float:
        async with self._lock:
            a = self._get_or_create(agent_id)
            a.waste_incidents += 1
            self._apply_delta(a, _PENALTY_WASTE)
            logger.warning("[Incentive] penalty waste %s → score=%.3f", agent_id, a.score)
            return a.score

    async def penalize_hoard(self, agent_id: str) -> float:
        async with self._lock:
            a = self._get_or_create(agent_id)
            a.hoard_incidents += 1
            self._apply_delta(a, _PENALTY_HOARD)
            logger.warning("[Incentive] penalty hoard %s → score=%.3f", agent_id, a.score)
            return a.score

    async def penalize_timeout(self, agent_id: str) -> float:
        async with self._lock:
            a = self._get_or_create(agent_id)
            a.timeout_incidents += 1
            self._apply_delta(a, _PENALTY_TIMEOUT)
            return a.score

    async def decay_all(self) -> None:
        """Decay scores toward 1.0 (neutral) each cycle."""
        async with self._lock:
            for a in self._agents.values():
                if a.score > 1.0:
                    a.score = max(1.0, a.score - _DECAY_PER_CYCLE)
                elif a.score < 1.0:
                    a.score = min(1.0, a.score + _DECAY_PER_CYCLE)

    def get_multiplier(self, agent_id: str) -> float:
        return self._agents.get(agent_id, AgentIncentiveState(
            agent_id=agent_id, score=1.0, cooperative_acts=0,
            waste_incidents=0, hoard_incidents=0, timeout_incidents=0,
        )).score

    def summary(self) -> IncentiveSummary:
        agents = list(self._agents.values())
        if not agents:
            return IncentiveSummary(
                summary_id=f"inc_{int(time.time())}",
                agents=[], top_agents=[], poor_agents=[],
                avg_score=1.0, explanation="No agent incentive data yet.",
            )
        avg   = sum(a.score for a in agents) / len(agents)
        top   = [a.agent_id for a in sorted(agents, key=lambda x: -x.score)[:3]]
        poor  = [a.agent_id for a in sorted(agents, key=lambda x: x.score)[:3]
                 if a.score < 0.80]
        return IncentiveSummary(
            summary_id=f"inc_{int(time.time())}",
            agents=agents,
            top_agents=top,
            poor_agents=poor,
            avg_score=avg,
            explanation=(f"Average incentive score: {avg:.3f}. "
                         f"{len(top)} top performers. {len(poor)} underperforming agent(s)."),
        )


_manager: Optional[IncentiveManager] = None


def get_manager() -> IncentiveManager:
    global _manager
    if _manager is None:
        _manager = IncentiveManager()
    return _manager


def get_multiplier(agent_id: str) -> float:
    return get_manager().get_multiplier(agent_id)


def summary() -> IncentiveSummary:
    return get_manager().summary()
