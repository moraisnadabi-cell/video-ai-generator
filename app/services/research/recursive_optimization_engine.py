"""Recursively optimizes research strategy by learning from prior cycles."""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

_MAX_GENERATIONS = 5
_TARGET_EFFICIENCY = 0.85


@dataclass
class OptimizationGeneration:
    generation: int
    strategy_score: float
    hypothesis_count: int
    success_rate: float
    delta_score: float
    mutations_applied: list[str]

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class RecursiveOptimizationResult:
    session_id: str
    generations_run: int
    final_strategy_score: float
    target_reached: bool
    history: list[OptimizationGeneration]
    created_at: str

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "generations_run": self.generations_run,
            "final_strategy_score": self.final_strategy_score,
            "target_reached": self.target_reached,
            "history": [h.to_dict() for h in self.history],
            "created_at": self.created_at,
        }


def run(
    initial_score: float = 0.50,
    hypothesis_count: int = 10,
    max_generations: int = _MAX_GENERATIONS,
) -> RecursiveOptimizationResult:
    history: list[OptimizationGeneration] = []
    score = initial_score

    for gen in range(max_generations):
        mutations = []
        delta = 0.0

        if score < 0.60:
            mutations.append("expand_domain_coverage")
            delta += 0.08
        if score < 0.75:
            mutations.append("increase_testability_weight")
            delta += 0.05
        if score >= 0.70:
            mutations.append("refine_causal_chains")
            delta += 0.03

        success_rate = round(min(1.0, score + 0.10), 3)
        new_score = round(min(1.0, score + delta), 3)

        history.append(
            OptimizationGeneration(
                generation=gen,
                strategy_score=new_score,
                hypothesis_count=hypothesis_count + gen * 2,
                success_rate=success_rate,
                delta_score=round(new_score - score, 3),
                mutations_applied=mutations,
            )
        )
        score = new_score
        if score >= _TARGET_EFFICIENCY:
            break

    return RecursiveOptimizationResult(
        session_id=str(uuid.uuid4()),
        generations_run=len(history),
        final_strategy_score=score,
        target_reached=score >= _TARGET_EFFICIENCY,
        history=history,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
