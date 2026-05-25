"""Manages multi-generation recursive exploration cycles."""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from typing import Any
from app.services.research.frontier_exploration_system import map_frontier, FrontierReport
from app.services.research.blindspot_detection_engine import detect as detect_blindspots, BlindspotReport

_MAX_CYCLES = 6


@dataclass
class ExplorationCycle:
    cycle_id: str
    generation: int
    domain: str
    frontier_report: dict
    blindspot_report: dict
    new_hypotheses_suggested: int
    converged: bool

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class ExplorationSession:
    session_id: str
    domain: str
    cycles: list[ExplorationCycle] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "domain": self.domain,
            "total_cycles": len(self.cycles),
            "converged": self.cycles[-1].converged if self.cycles else False,
            "cycles": [c.to_dict() for c in self.cycles],
        }


def run_exploration(
    domain: str,
    hypotheses: list[dict],
    experiments: list[dict],
    max_cycles: int = _MAX_CYCLES,
) -> ExplorationSession:
    session = ExplorationSession(session_id=str(uuid.uuid4()), domain=domain)
    current_hypotheses = list(hypotheses)

    for gen in range(max_cycles):
        frontier = map_frontier(domain, len(current_hypotheses))
        blindspots = detect_blindspots(current_hypotheses, experiments)

        new_suggested = frontier.unexplored_count + blindspots.total
        converged = frontier.unexplored_count == 0 and blindspots.total == 0

        cycle = ExplorationCycle(
            cycle_id=str(uuid.uuid4()),
            generation=gen,
            domain=domain,
            frontier_report=frontier.to_dict(),
            blindspot_report=blindspots.to_dict(),
            new_hypotheses_suggested=new_suggested,
            converged=converged,
        )
        session.cycles.append(cycle)

        if converged:
            break

        current_hypotheses = current_hypotheses + [
            {"hypothesis_id": str(uuid.uuid4()), "domain": domain,
             "confidence": 0.60, "strategic_value": 0.65, "novelty": 0.75,
             "testability": 0.70, "generation": gen + 1, "parent_id": None,
             "statement": f"[AUTO-GEN gen={gen+1}] Explore {domain} blindspot"}
            for _ in range(min(new_suggested, 3))
        ]

    return session
