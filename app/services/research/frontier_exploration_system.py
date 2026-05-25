"""Explores the research frontier — identifies unexplored hypothesis space."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class FrontierPoint:
    frontier_id: str
    domain: str
    description: str
    exploration_score: float
    estimated_novelty: float
    required_generation: int
    is_explored: bool

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class FrontierReport:
    total_frontier_points: int
    unexplored_count: int
    highest_novelty: float
    frontier_points: list[FrontierPoint]

    def to_dict(self) -> dict:
        return {
            "total_frontier_points": self.total_frontier_points,
            "unexplored_count": self.unexplored_count,
            "highest_novelty": self.highest_novelty,
            "frontier_points": [f.to_dict() for f in self.frontier_points],
        }


_FRONTIER_TEMPLATES = [
    ("meta-learning optimization", 0.90, 0.88, 3),
    ("cross-domain causal transfer", 0.85, 0.92, 4),
    ("adversarial hypothesis stress-testing", 0.78, 0.85, 2),
    ("emergent behavior detection", 0.72, 0.95, 4),
    ("zero-shot hypothesis extrapolation", 0.68, 0.97, 5),
]


def map_frontier(
    domain: str,
    existing_hypothesis_count: int,
) -> FrontierReport:
    explored_thresh = min(existing_hypothesis_count // 3, 2)
    points: list[FrontierPoint] = []
    for i, (desc, exp_score, novelty, req_gen) in enumerate(_FRONTIER_TEMPLATES):
        is_explored = i < explored_thresh
        points.append(
            FrontierPoint(
                frontier_id=str(uuid.uuid4()),
                domain=domain,
                description=desc,
                exploration_score=exp_score,
                estimated_novelty=novelty,
                required_generation=req_gen,
                is_explored=is_explored,
            )
        )

    unexplored = sum(1 for p in points if not p.is_explored)
    highest = max((p.estimated_novelty for p in points), default=0.0)
    return FrontierReport(
        total_frontier_points=len(points),
        unexplored_count=unexplored,
        highest_novelty=highest,
        frontier_points=points,
    )
