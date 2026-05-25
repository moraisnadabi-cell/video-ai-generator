"""
Resource Priority Manager — Phase 16.
Maintains priority queues per resource type and enforces SLA tiers.
Handles priority bumping, demotion, expiry, and SLA enforcement.
"""
from __future__ import annotations

import asyncio
import heapq
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_SLA_TIERS: Dict[str, float] = {
    "critical":  0.90,
    "high":      0.75,
    "medium":    0.50,
    "low":       0.25,
    "background": 0.10,
}
_ENTRY_TTL = 600.0  # 10 min


@dataclass(order=True)
class PriorityEntry:
    neg_priority: float         # negative so heapq gives highest first
    entry_id:     str = field(compare=False)
    resource_type: str = field(compare=False)
    requester:    str = field(compare=False)
    quantity:     float = field(compare=False)
    sla_tier:     str = field(compare=False)
    context:      Dict[str, Any] = field(compare=False, default_factory=dict)
    created_at:   float = field(compare=False, default_factory=time.time)

    def is_expired(self) -> bool:
        return (time.time() - self.created_at) > _ENTRY_TTL

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entry_id":      self.entry_id,
            "resource_type": self.resource_type,
            "requester":     self.requester,
            "quantity":      round(self.quantity, 3),
            "priority":      round(-self.neg_priority, 3),
            "sla_tier":      self.sla_tier,
        }


@dataclass
class PriorityQueueState:
    state_id:     str
    queues:       Dict[str, List[Dict[str, Any]]]
    queue_depths: Dict[str, int]
    sla_pressure: Dict[str, float]
    expired_purged: int
    explanation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state_id":      self.state_id,
            "queues":        self.queues,
            "queue_depths":  self.queue_depths,
            "sla_pressure":  {k: round(v, 3) for k, v in self.sla_pressure.items()},
            "expired_purged": self.expired_purged,
            "explanation":   self.explanation,
        }


class ResourcePriorityManager:
    def __init__(self) -> None:
        self._queues: Dict[str, List[PriorityEntry]] = {}
        self._lock = asyncio.Lock()
        self._purge_count = 0

    def _get_queue(self, resource_type: str) -> List[PriorityEntry]:
        if resource_type not in self._queues:
            self._queues[resource_type] = []
        return self._queues[resource_type]

    async def enqueue(
        self,
        resource_type: str,
        requester:     str,
        quantity:      float,
        sla_tier:      str = "medium",
        context:       Optional[Dict[str, Any]] = None,
    ) -> str:
        priority = _SLA_TIERS.get(sla_tier, 0.50)
        entry = PriorityEntry(
            neg_priority=-priority,
            entry_id=f"pq_{uuid.uuid4().hex[:10]}",
            resource_type=resource_type,
            requester=requester,
            quantity=quantity,
            sla_tier=sla_tier,
            context=context or {},
        )
        async with self._lock:
            q = self._get_queue(resource_type)
            heapq.heappush(q, entry)
            logger.debug("[Priority] enqueued %s %s pri=%.2f", resource_type, entry.entry_id, priority)
            return entry.entry_id

    async def dequeue_top(self, resource_type: str) -> Optional[PriorityEntry]:
        async with self._lock:
            q = self._get_queue(resource_type)
            while q:
                entry = heapq.heappop(q)
                if not entry.is_expired():
                    return entry
                self._purge_count += 1
            return None

    async def bump_priority(self, entry_id: str, resource_type: str, new_priority: float) -> bool:
        async with self._lock:
            q = self._get_queue(resource_type)
            for e in q:
                if e.entry_id == entry_id:
                    e.neg_priority = -min(1.0, new_priority)
                    heapq.heapify(q)
                    return True
            return False

    async def purge_expired(self) -> int:
        async with self._lock:
            purged = 0
            for rtype in list(self._queues.keys()):
                before = len(self._queues[rtype])
                self._queues[rtype] = [e for e in self._queues[rtype] if not e.is_expired()]
                heapq.heapify(self._queues[rtype])
                purged += before - len(self._queues[rtype])
            self._purge_count += purged
            return purged

    def state(self) -> PriorityQueueState:
        queues_out: Dict[str, List[Dict[str, Any]]] = {}
        depths: Dict[str, int] = {}
        sla_pressure: Dict[str, float] = {}
        for rtype, q in self._queues.items():
            active = [e for e in q if not e.is_expired()]
            queues_out[rtype] = [e.to_dict() for e in sorted(active, key=lambda x: x.neg_priority)]
            depths[rtype] = len(active)
            if active:
                avg_pri = sum(-e.neg_priority for e in active) / len(active)
                sla_pressure[rtype] = round(avg_pri, 3)

        notes = []
        high_pressure = [k for k, v in sla_pressure.items() if v >= 0.70]
        if high_pressure:
            notes.append(f"High SLA pressure on: {', '.join(high_pressure)}.")
        else:
            notes.append("Priority queues nominal.")

        return PriorityQueueState(
            state_id=f"pq_state_{int(time.time())}",
            queues=queues_out,
            queue_depths=depths,
            sla_pressure=sla_pressure,
            expired_purged=self._purge_count,
            explanation=" ".join(notes),
        )


_manager: Optional[ResourcePriorityManager] = None


def get_priority_manager() -> ResourcePriorityManager:
    global _manager
    if _manager is None:
        _manager = ResourcePriorityManager()
    return _manager


def state() -> PriorityQueueState:
    return get_priority_manager().state()
