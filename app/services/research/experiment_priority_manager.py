"""Manages priority queues for pending experiments."""
from __future__ import annotations
import heapq
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass(order=True)
class _PriorityEntry:
    neg_priority: float
    campaign_id: str = field(compare=False)
    experiment_id: str = field(compare=False)
    hypothesis_id: str = field(compare=False)
    enqueued_at: str = field(compare=False)


@dataclass
class QueueSnapshot:
    depth: int
    top: dict | None
    entries: list[dict]

    def to_dict(self) -> dict:
        return {"depth": self.depth, "top": self.top, "entries": self.entries}


class ExperimentPriorityManager:
    def __init__(self) -> None:
        self._heap: list[_PriorityEntry] = []

    def enqueue(self, experiment_id: str, campaign_id: str, hypothesis_id: str, priority: float) -> None:
        entry = _PriorityEntry(
            neg_priority=-priority,
            campaign_id=campaign_id,
            experiment_id=experiment_id,
            hypothesis_id=hypothesis_id,
            enqueued_at=datetime.now(timezone.utc).isoformat(),
        )
        heapq.heappush(self._heap, entry)

    def dequeue(self) -> _PriorityEntry | None:
        if not self._heap:
            return None
        return heapq.heappop(self._heap)

    def snapshot(self) -> QueueSnapshot:
        top = None
        if self._heap:
            e = self._heap[0]
            top = {
                "experiment_id": e.experiment_id,
                "priority": -e.neg_priority,
                "campaign_id": e.campaign_id,
            }
        entries = [
            {"experiment_id": e.experiment_id, "priority": -e.neg_priority, "campaign_id": e.campaign_id}
            for e in sorted(self._heap)
        ]
        return QueueSnapshot(depth=len(self._heap), top=top, entries=entries)


_mgr = ExperimentPriorityManager()


def get_priority_manager() -> ExperimentPriorityManager:
    return _mgr
