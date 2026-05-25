"""
Workload Optimizer — Phase 16.
Applies bin-packing and first-fit-decreasing heuristics to minimize
resource fragmentation and maximize utilization across cognitive agents.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_BIN_CAPACITY_DEFAULT: Dict[str, float] = {
    "cpu":        100.0,
    "memory":     256.0,
    "attention":  10.0,
    "inference":  50.0,
    "gpu":        8.0,
    "bandwidth":  1000.0,
    "storage":    10000.0,
}


@dataclass
class WorkloadItem:
    item_id:       str
    agent_id:      str
    resource_type: str
    size:          float
    priority:      float = 0.5

    def to_dict(self) -> Dict[str, Any]:
        return {"item_id": self.item_id, "agent_id": self.agent_id,
                "resource_type": self.resource_type, "size": round(self.size, 3),
                "priority": round(self.priority, 3)}


@dataclass
class Bin:
    bin_id:        str
    resource_type: str
    capacity:      float
    used:          float = 0.0
    items:         List[WorkloadItem] = field(default_factory=list)

    @property
    def free(self) -> float:
        return self.capacity - self.used

    @property
    def utilization(self) -> float:
        return round(self.used / self.capacity, 4) if self.capacity > 0 else 0.0


@dataclass
class OptimizationPlan:
    plan_id:            str
    bins:               List[Dict[str, Any]]
    total_bins:         int
    avg_utilization:    float
    unplaced_items:     List[Dict[str, Any]]
    fragmentation_score: float
    savings_estimate:   float
    explanation:        str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id":             self.plan_id,
            "bins":                self.bins,
            "total_bins":          self.total_bins,
            "avg_utilization":     round(self.avg_utilization, 3),
            "unplaced_items":      self.unplaced_items,
            "fragmentation_score": round(self.fragmentation_score, 3),
            "savings_estimate":    round(self.savings_estimate, 3),
            "explanation":         self.explanation,
        }


def optimize(
    workloads: List[Dict[str, Any]],
    bin_capacities: Optional[Dict[str, float]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> OptimizationPlan:
    """
    workloads: list of dicts with agent_id, resource_type, size, priority
    bin_capacities: per resource_type capacity override
    """
    caps = {**_BIN_CAPACITY_DEFAULT, **(bin_capacities or {})}

    # Build WorkloadItem list, sort by size desc (FFD)
    items = []
    for w in workloads:
        items.append(WorkloadItem(
            item_id=f"wl_{uuid.uuid4().hex[:8]}",
            agent_id=w.get("agent_id", "unknown"),
            resource_type=w.get("resource_type", "cpu"),
            size=float(w.get("size", 1.0)),
            priority=float(w.get("priority", 0.5)),
        ))
    items.sort(key=lambda x: (-x.priority, -x.size))

    # Bin-packing per resource type
    bins_by_type: Dict[str, List[Bin]] = {}
    unplaced: List[WorkloadItem] = []

    for item in items:
        rt  = item.resource_type
        cap = caps.get(rt, 100.0)
        if rt not in bins_by_type:
            bins_by_type[rt] = []

        placed = False
        for b in bins_by_type[rt]:
            if b.free >= item.size:
                b.items.append(item)
                b.used += item.size
                placed = True
                break

        if not placed:
            if item.size <= cap:
                nb = Bin(bin_id=f"bin_{uuid.uuid4().hex[:8]}", resource_type=rt, capacity=cap)
                nb.items.append(item)
                nb.used = item.size
                bins_by_type[rt].append(nb)
            else:
                unplaced.append(item)

    all_bins = [b for bl in bins_by_type.values() for b in bl]
    avg_util = sum(b.utilization for b in all_bins) / max(len(all_bins), 1)
    frag     = 1.0 - avg_util
    savings  = sum(b.free for b in all_bins) * 0.5   # estimate reclaimable

    bins_out = []
    for b in all_bins:
        bins_out.append({
            "bin_id":        b.bin_id,
            "resource_type": b.resource_type,
            "capacity":      b.capacity,
            "used":          round(b.used, 3),
            "utilization":   b.utilization,
            "item_count":    len(b.items),
            "items":         [i.to_dict() for i in b.items],
        })

    notes = []
    if frag > 0.30:
        notes.append(f"High fragmentation ({frag:.1%}). Consider merging bins.")
    if unplaced:
        notes.append(f"{len(unplaced)} item(s) could not be placed — exceed bin capacity.")
    if not notes:
        notes.append(f"Workload optimized. {len(all_bins)} bin(s), avg utilization {avg_util:.1%}.")

    return OptimizationPlan(
        plan_id=f"opt_{uuid.uuid4().hex[:10]}",
        bins=bins_out,
        total_bins=len(all_bins),
        avg_utilization=avg_util,
        unplaced_items=[i.to_dict() for i in unplaced],
        fragmentation_score=frag,
        savings_estimate=savings,
        explanation=" ".join(notes),
    )
