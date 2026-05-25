"""
Resource Registry — Phase 16.
Maintains a live catalog of all compute resources in the cognitive economy.
Each resource entry tracks capacity, availability, owner, tier, and scarcity index.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_SCARCITY_HIGH_THRESHOLD = 0.75
_SCARCITY_CRITICAL_THRESHOLD = 0.90


@dataclass
class ResourceEntry:
    resource_id:   str
    resource_type: str
    capacity:      float
    available:     float
    reserved:      float
    owner:         str
    tier:          str           # standard / premium / critical
    tags:          List[str]
    registered_at: float = field(default_factory=time.time)
    updated_at:    float = field(default_factory=time.time)

    @property
    def utilization(self) -> float:
        if self.capacity <= 0:
            return 0.0
        return round(1.0 - (self.available / self.capacity), 4)

    @property
    def scarcity_index(self) -> float:
        return round(min(1.0, self.utilization + (self.reserved / max(self.capacity, 0.001)) * 0.3), 4)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "resource_id":   self.resource_id,
            "resource_type": self.resource_type,
            "capacity":      round(self.capacity, 3),
            "available":     round(self.available, 3),
            "reserved":      round(self.reserved, 3),
            "utilization":   self.utilization,
            "scarcity_index": self.scarcity_index,
            "owner":         self.owner,
            "tier":          self.tier,
            "tags":          self.tags,
        }


@dataclass
class RegistrySnapshot:
    snapshot_id:     str
    total_resources: int
    by_type:         Dict[str, Dict[str, float]]
    scarcity_alerts: List[Dict[str, Any]]
    healthy_count:   int
    scarce_count:    int
    critical_count:  int
    overall_health:  float
    explanation:     str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "snapshot_id":     self.snapshot_id,
            "total_resources": self.total_resources,
            "by_type":         self.by_type,
            "scarcity_alerts": self.scarcity_alerts,
            "healthy_count":   self.healthy_count,
            "scarce_count":    self.scarce_count,
            "critical_count":  self.critical_count,
            "overall_health":  round(self.overall_health, 3),
            "explanation":     self.explanation,
        }


class ResourceRegistry:
    def __init__(self) -> None:
        self._resources: Dict[str, ResourceEntry] = {}
        self._lock = asyncio.Lock()
        self._seed_defaults()

    def _seed_defaults(self) -> None:
        defaults = [
            ("cpu",       100.0, "system", "standard"),
            ("memory",    256.0, "system", "standard"),
            ("attention", 10.0,  "system", "premium"),
            ("bandwidth", 1000.0,"system", "standard"),
            ("inference", 50.0,  "system", "critical"),
            ("storage",   10000.0,"system","standard"),
            ("gpu",       8.0,   "system", "premium"),
        ]
        for rtype, cap, owner, tier in defaults:
            rid = f"res_{rtype}_system"
            self._resources[rid] = ResourceEntry(
                resource_id=rid,
                resource_type=rtype,
                capacity=cap,
                available=cap * 0.85,
                reserved=cap * 0.05,
                owner=owner,
                tier=tier,
                tags=["default"],
            )

    async def register(
        self, resource_type: str, capacity: float,
        owner: str, tier: str = "standard", tags: Optional[List[str]] = None,
    ) -> ResourceEntry:
        async with self._lock:
            rid = f"res_{uuid.uuid4().hex[:10]}"
            entry = ResourceEntry(
                resource_id=rid,
                resource_type=resource_type,
                capacity=capacity,
                available=capacity,
                reserved=0.0,
                owner=owner,
                tier=tier,
                tags=tags or [],
            )
            self._resources[rid] = entry
            logger.info("[Registry] registered resource=%s type=%s capacity=%.1f", rid, resource_type, capacity)
            return entry

    async def update_availability(self, resource_id: str, available: float, reserved: float = 0.0) -> None:
        async with self._lock:
            if resource_id in self._resources:
                r = self._resources[resource_id]
                r.available = max(0.0, available)
                r.reserved  = max(0.0, reserved)
                r.updated_at = time.time()

    async def deregister(self, resource_id: str) -> bool:
        async with self._lock:
            return self._resources.pop(resource_id, None) is not None

    def snapshot(self) -> RegistrySnapshot:
        resources = list(self._resources.values())
        by_type: Dict[str, Dict[str, float]] = {}
        for r in resources:
            if r.resource_type not in by_type:
                by_type[r.resource_type] = {"capacity": 0.0, "available": 0.0, "reserved": 0.0}
            by_type[r.resource_type]["capacity"]  += r.capacity
            by_type[r.resource_type]["available"] += r.available
            by_type[r.resource_type]["reserved"]  += r.reserved

        alerts = []
        healthy = scarce = critical = 0
        for r in resources:
            si = r.scarcity_index
            if si >= _SCARCITY_CRITICAL_THRESHOLD:
                critical += 1
                alerts.append({"resource_id": r.resource_id, "type": r.resource_type,
                                "scarcity": round(si, 3), "severity": "critical"})
            elif si >= _SCARCITY_HIGH_THRESHOLD:
                scarce += 1
                alerts.append({"resource_id": r.resource_id, "type": r.resource_type,
                                "scarcity": round(si, 3), "severity": "warning"})
            else:
                healthy += 1

        total = len(resources) or 1
        health = 1.0 - (critical * 0.3 + scarce * 0.1) / total
        notes = []
        if critical > 0:
            notes.append(f"{critical} resource(s) critically scarce.")
        if scarce > 0:
            notes.append(f"{scarce} resource(s) under pressure.")
        if not notes:
            notes.append("All resources healthy.")

        return RegistrySnapshot(
            snapshot_id=f"reg_{int(time.time())}",
            total_resources=len(resources),
            by_type={k: {sk: round(sv, 3) for sk, sv in v.items()} for k, v in by_type.items()},
            scarcity_alerts=alerts,
            healthy_count=healthy,
            scarce_count=scarce,
            critical_count=critical,
            overall_health=round(max(0.0, health), 3),
            explanation=" ".join(notes),
        )

    def list_by_type(self, resource_type: str) -> List[ResourceEntry]:
        return [r for r in self._resources.values() if r.resource_type == resource_type]

    def get(self, resource_id: str) -> Optional[ResourceEntry]:
        return self._resources.get(resource_id)


_registry: Optional[ResourceRegistry] = None


def get_registry() -> ResourceRegistry:
    global _registry
    if _registry is None:
        _registry = ResourceRegistry()
    return _registry


def snapshot() -> RegistrySnapshot:
    return get_registry().snapshot()
