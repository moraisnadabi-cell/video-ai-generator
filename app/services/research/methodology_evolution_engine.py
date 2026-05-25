"""Evolves research methodology based on performance across generations."""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class MethodologyVersion:
    version_id: str
    generation: int
    test_types: list[str]
    priority_strategy: str
    branching_factor: int
    max_depth: int
    performance_score: float
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class MethodologyEvolutionEngine:
    def __init__(self) -> None:
        self._versions: list[MethodologyVersion] = []
        self._current = MethodologyVersion(
            version_id=str(uuid.uuid4()),
            generation=0,
            test_types=["correlation", "ablation"],
            priority_strategy="rank_score",
            branching_factor=3,
            max_depth=3,
            performance_score=0.50,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self._versions.append(self._current)

    def evolve(self, performance_feedback: float) -> MethodologyVersion:
        gen = self._current.generation + 1
        test_types = list(self._current.test_types)
        branching = self._current.branching_factor
        depth = self._current.max_depth

        if performance_feedback >= 0.75 and "counterfactual" not in test_types:
            test_types.append("counterfactual")
        if performance_feedback >= 0.85 and "rct" not in test_types:
            test_types.append("rct")
        if performance_feedback < 0.50:
            branching = max(2, branching - 1)
        if performance_feedback >= 0.80:
            depth = min(6, depth + 1)

        new_version = MethodologyVersion(
            version_id=str(uuid.uuid4()),
            generation=gen,
            test_types=test_types,
            priority_strategy="composite_score" if performance_feedback >= 0.70 else "rank_score",
            branching_factor=branching,
            max_depth=depth,
            performance_score=round(min(1.0, performance_feedback + 0.05), 3),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self._current = new_version
        self._versions.append(new_version)
        return new_version

    def current(self) -> MethodologyVersion:
        return self._current

    def history(self) -> list[dict]:
        return [v.to_dict() for v in self._versions]


_engine = MethodologyEvolutionEngine()


def get_evolution_engine() -> MethodologyEvolutionEngine:
    return _engine
