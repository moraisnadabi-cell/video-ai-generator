"""Tracks recursive depth, convergence, and branching metrics."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class RecursiveMetrics:
    total_hypotheses: int
    max_depth: int
    avg_depth: float
    branching_factor: float
    convergence_rate: float
    depth_distribution: dict

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def compute(hypotheses: list[dict]) -> RecursiveMetrics:
    if not hypotheses:
        return RecursiveMetrics(0, 0, 0.0, 0.0, 0.0, {})

    depths = [h.get("generation", 0) for h in hypotheses]
    max_d = max(depths, default=0)
    avg_d = round(sum(depths) / len(depths), 2)

    depth_dist: dict[str, int] = {}
    for d in depths:
        depth_dist[str(d)] = depth_dist.get(str(d), 0) + 1

    parents = [h.get("parent_id") for h in hypotheses if h.get("parent_id")]
    branching = round(len(parents) / max(1, len(set(parents))), 2) if parents else 1.0

    confirmed = sum(1 for h in hypotheses if h.get("status") == "confirmed")
    convergence = round(confirmed / len(hypotheses), 3)

    return RecursiveMetrics(
        total_hypotheses=len(hypotheses),
        max_depth=max_d,
        avg_depth=avg_d,
        branching_factor=branching,
        convergence_rate=convergence,
        depth_distribution=depth_dist,
    )
