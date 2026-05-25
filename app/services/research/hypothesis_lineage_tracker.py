"""Tracks lineage relationships between hypothesis generations."""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class LineageRecord:
    lineage_id: str
    root_id: str
    hypothesis_id: str
    ancestor_ids: list[str]
    evolution_step: int
    mutation_type: str
    delta_confidence: float
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class LineageTree:
    root_id: str
    records: list[LineageRecord]

    def depth(self) -> int:
        return max((r.evolution_step for r in self.records), default=0)

    def to_dict(self) -> dict:
        return {
            "root_id": self.root_id,
            "total_records": len(self.records),
            "max_depth": self.depth(),
            "records": [r.to_dict() for r in self.records],
        }


class HypothesisLineageTracker:
    def __init__(self) -> None:
        self._trees: dict[str, LineageTree] = {}

    def record(
        self,
        root_id: str,
        hypothesis_id: str,
        ancestor_ids: list[str],
        evolution_step: int,
        mutation_type: str,
        delta_confidence: float,
    ) -> LineageRecord:
        lr = LineageRecord(
            lineage_id=str(uuid.uuid4()),
            root_id=root_id,
            hypothesis_id=hypothesis_id,
            ancestor_ids=ancestor_ids,
            evolution_step=evolution_step,
            mutation_type=mutation_type,
            delta_confidence=delta_confidence,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        tree = self._trees.setdefault(root_id, LineageTree(root_id=root_id, records=[]))
        tree.records.append(lr)
        return lr

    def get_tree(self, root_id: str) -> LineageTree | None:
        return self._trees.get(root_id)

    def all_trees(self) -> list[dict]:
        return [t.to_dict() for t in self._trees.values()]


_tracker = HypothesisLineageTracker()


def get_lineage_tracker() -> HypothesisLineageTracker:
    return _tracker
