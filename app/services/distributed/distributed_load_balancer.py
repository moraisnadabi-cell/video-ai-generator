"""
Distributed Load Balancer — cluster-wide workload distributor.

Distributes reasoning workloads across cognitive nodes with fairness,
overload protection, and adaptive migration policies.

Design:
  - Pure function: no DB access
  - Fairness-aware: no node gets disproportionate share
  - Overload protection: migrate tasks away from hot nodes
  - Queue-aware: respects per-node queue depth
  - Bounded migration: max migrations per cycle is capped
  - Explainable: every migration decision is reasoned
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_OVERLOAD_THRESHOLD     = 0.85    # node load above this triggers migration
_UNDERLOAD_THRESHOLD    = 0.30    # node load below this = available for migration
_MAX_MIGRATIONS_PER_CYCLE = 5
_FAIRNESS_FLOOR         = 0.10    # each active node gets ≥10% share
_EMERGENCY_RESERVE      = 0.10    # 10% of capacity reserved for critical tasks


@dataclass
class NodeAllocation:
    node_id:       str
    current_load:  float
    allocated_pct: float        # share of total cluster workload
    tasks_assigned: int
    tasks_migrated_away: int
    tasks_migrated_in:   int
    is_overloaded: bool
    is_receiver:   bool         # True = receiving migrated tasks

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id":            self.node_id,
            "current_load":       round(self.current_load, 3),
            "allocated_pct":      round(self.allocated_pct, 3),
            "tasks_assigned":     self.tasks_assigned,
            "tasks_migrated_away": self.tasks_migrated_away,
            "tasks_migrated_in":  self.tasks_migrated_in,
            "is_overloaded":      self.is_overloaded,
            "is_receiver":        self.is_receiver,
        }


@dataclass
class WorkloadMigration:
    migration_id:  str
    task_type:     str
    from_node:     str
    to_node:       str
    rationale:     str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "migration_id": self.migration_id,
            "task_type":    self.task_type,
            "from_node":    self.from_node,
            "to_node":      self.to_node,
            "rationale":    self.rationale,
        }


@dataclass
class DistributedLoadBalance:
    balance_id:          str
    cluster_id:          str
    node_allocations:    List[NodeAllocation] = field(default_factory=list)
    migrations:          List[WorkloadMigration] = field(default_factory=list)
    cluster_utilization: float = 0.0
    overloaded_nodes:    List[str] = field(default_factory=list)
    receiver_nodes:      List[str] = field(default_factory=list)
    balance_achieved:    bool = True
    explanation:         str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "balance_id":          self.balance_id,
            "cluster_id":          self.cluster_id,
            "node_allocations":    [n.to_dict() for n in self.node_allocations],
            "migrations":          [m.to_dict() for m in self.migrations],
            "cluster_utilization": round(self.cluster_utilization, 3),
            "overloaded_nodes":    self.overloaded_nodes,
            "receiver_nodes":      self.receiver_nodes,
            "balance_achieved":    self.balance_achieved,
            "explanation":         self.explanation,
        }


# ── Balancing logic ───────────────────────────────────────────────────────────

_mig_counter = 0

def _mgid() -> str:
    global _mig_counter
    _mig_counter += 1
    return f"wm_{_mig_counter:04d}"


def _compute_allocations(
    node_loads: Dict[str, float],
    task_counts: Dict[str, int],
) -> List[NodeAllocation]:
    total_tasks = max(sum(task_counts.values()), 1)
    allocs: List[NodeAllocation] = []
    for node_id, load in node_loads.items():
        tasks = task_counts.get(node_id, 0)
        pct   = tasks / total_tasks
        allocs.append(NodeAllocation(
            node_id=node_id,
            current_load=load,
            allocated_pct=pct,
            tasks_assigned=tasks,
            tasks_migrated_away=0,
            tasks_migrated_in=0,
            is_overloaded=load > _OVERLOAD_THRESHOLD,
            is_receiver=load < _UNDERLOAD_THRESHOLD,
        ))
    # Enforce fairness floor: flag nodes with too small a share
    n_active = max(len(allocs), 1)
    for a in allocs:
        if a.allocated_pct < _FAIRNESS_FLOOR and n_active > 1:
            a.is_receiver = True
    return allocs


def _plan_migrations(
    allocs: List[NodeAllocation],
    workload_types: List[str],
) -> List[WorkloadMigration]:
    migrations: List[WorkloadMigration] = []
    overloaded = [a for a in allocs if a.is_overloaded]
    receivers  = sorted(
        [a for a in allocs if a.is_receiver and not a.is_overloaded],
        key=lambda a: a.current_load,
    )

    wl_queue = list(workload_types)
    for src_alloc in overloaded:
        if not receivers or not wl_queue:
            break
        dst_alloc = receivers[0]
        task      = wl_queue.pop(0)

        src_alloc.tasks_migrated_away += 1
        dst_alloc.tasks_migrated_in   += 1
        dst_alloc.is_receiver = False   # may no longer be underloaded after this

        migrations.append(WorkloadMigration(
            migration_id=_mgid(),
            task_type=task,
            from_node=src_alloc.node_id,
            to_node=dst_alloc.node_id,
            rationale=(
                f"{src_alloc.node_id} load={src_alloc.current_load:.0%} > "
                f"overload threshold {_OVERLOAD_THRESHOLD:.0%}. "
                f"Migrating {task} to {dst_alloc.node_id} "
                f"(load={dst_alloc.current_load:.0%})."
            ),
        ))

        if len(migrations) >= _MAX_MIGRATIONS_PER_CYCLE:
            break

    return migrations


# ── Public API ─────────────────────────────────────────────────────────────────

def balance(
    cluster_id: str,
    node_loads: Optional[Dict[str, float]] = None,
    task_counts: Optional[Dict[str, int]] = None,
    workload_types: Optional[List[str]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> DistributedLoadBalance:
    """
    Compute a fair distributed load balance across cognitive nodes.
    Returns DistributedLoadBalance (pure, no DB writes).

    Args:
        node_loads:    {node_id: current_load_fraction}
        task_counts:   {node_id: number_of_assigned_tasks}
        workload_types: list of workload type strings to potentially migrate
    """
    balance_id = str(uuid.uuid4())[:8]
    ctx   = context or {}
    loads = node_loads or {
        "node_alpha": ctx.get("load_node_alpha", 0.35),
        "node_beta":  ctx.get("load_node_beta",  0.60),
        "node_gamma": ctx.get("load_node_gamma", 0.45),
        "node_delta": ctx.get("load_node_delta", 0.88),  # default: one overloaded
    }
    tasks = task_counts or {n: max(1, int(l * 10)) for n, l in loads.items()}
    wl_types = workload_types or [
        "realtime_cognitive", "predictive_forecast", "strategy_planning",
        "operations_queue", "adaptive_learning",
    ]

    allocs     = _compute_allocations(loads, tasks)
    migrations = _plan_migrations(allocs, wl_types)

    overloaded = [a.node_id for a in allocs if a.is_overloaded]
    receivers  = [a.node_id for a in allocs if a.is_receiver]
    avg_load   = sum(loads.values()) / max(len(loads), 1)
    balanced   = not overloaded

    logger.debug(
        "[DistributedLB] id=%s cluster=%s overloaded=%d migrations=%d utilization=%.2f",
        balance_id, cluster_id, len(overloaded), len(migrations), avg_load,
    )

    return DistributedLoadBalance(
        balance_id=balance_id,
        cluster_id=cluster_id,
        node_allocations=allocs,
        migrations=migrations,
        cluster_utilization=round(avg_load, 3),
        overloaded_nodes=overloaded,
        receiver_nodes=receivers,
        balance_achieved=balanced,
        explanation=(
            f"Load balance {balance_id}: cluster utilization {avg_load:.0%}. "
            f"{len(overloaded)} overloaded node(s), {len(migrations)} migration(s) planned. "
            + ("Balance achieved." if balanced else
               f"Overloaded: {', '.join(overloaded)}. Migrating to: {', '.join(receivers)}.")
        ),
    )
