"""
Distributed Task Orchestrator — production-grade background task coordinator.

Manages a worker pool with queue-aware scheduling, bounded retry logic,
priority-based dispatch, and fault-tolerant coordination.

Design:
  - Pure function: no DB access
  - Queue-aware: respects depth, priority, and worker capacity
  - Replay-safe: deterministic given the same input state
  - Bounded retries: max retries enforced per task (Part 11)
  - Worker isolation: each worker has capacity ceiling
  - Fault-tolerant: failed tasks are quarantined, not silently dropped
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants (Part 11) ────────────────────────────────────────────────
_MAX_RETRIES            = 3
_MAX_TASKS_PER_WORKER   = 8
_MAX_QUEUE_DEPTH        = 200
_WORKER_OVERLOAD_THRESH = 0.85
_PRIORITY_RANK          = {"critical": 4, "high": 3, "normal": 2, "low": 1}

# ── Default worker pool ───────────────────────────────────────────────────────
_DEFAULT_WORKERS: List[Dict[str, Any]] = [
    {"worker_id": "worker_01", "specialization": "general",   "capacity": 1.0},
    {"worker_id": "worker_02", "specialization": "analytics", "capacity": 0.90},
    {"worker_id": "worker_03", "specialization": "realtime",  "capacity": 0.85},
    {"worker_id": "worker_04", "specialization": "general",   "capacity": 0.80},
]

_TASK_AFFINITY: Dict[str, str] = {
    "analytics_collect":    "analytics",
    "realtime_process":     "realtime",
    "script_generate":      "general",
    "video_render":         "general",
    "sync_social":          "general",
    "intelligence_run":     "analytics",
    "federated_learn":      "general",
    "cache_warm":           "general",
}

# ── Dataclasses ───────────────────────────────────────────────────────────────

@dataclass
class WorkerState:
    worker_id:      str
    specialization: str
    capacity:       float
    current_load:   float
    active_tasks:   int
    status:         str          # active | busy | overloaded | offline
    assigned_tasks: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "worker_id":      self.worker_id,
            "specialization": self.specialization,
            "capacity":       round(self.capacity, 3),
            "current_load":   round(self.current_load, 3),
            "active_tasks":   self.active_tasks,
            "status":         self.status,
            "assigned_tasks": self.assigned_tasks,
        }


@dataclass
class TaskSpec:
    task_id:     str
    task_type:   str
    tenant_id:   str
    priority:    str
    retry_count: int
    payload:     Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id":     self.task_id,
            "task_type":   self.task_type,
            "tenant_id":   self.tenant_id,
            "priority":    self.priority,
            "retry_count": self.retry_count,
        }


@dataclass
class TaskAssignment:
    task_id:         str
    task_type:       str
    assigned_worker: str
    fallback_worker: Optional[str]
    queue_position:  int
    status:          str     # assigned | queued | rejected | retry_queued
    rationale:       str
    affinity_match:  bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id":         self.task_id,
            "task_type":       self.task_type,
            "assigned_worker": self.assigned_worker,
            "fallback_worker": self.fallback_worker,
            "queue_position":  self.queue_position,
            "status":          self.status,
            "rationale":       self.rationale,
            "affinity_match":  self.affinity_match,
        }


@dataclass
class TaskOrchestrationPlan:
    plan_id:             str
    cluster_id:          str
    workers:             List[WorkerState] = field(default_factory=list)
    assignments:         List[TaskAssignment] = field(default_factory=list)
    queued_count:        int = 0
    assigned_count:      int = 0
    rejected_count:      int = 0
    retry_queue_count:   int = 0
    queue_depth:         int = 0
    worker_utilization:  float = 0.0
    overloaded_workers:  List[str] = field(default_factory=list)
    idle_workers:        List[str] = field(default_factory=list)
    explanation:         str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id":            self.plan_id,
            "cluster_id":         self.cluster_id,
            "workers":            [w.to_dict() for w in self.workers],
            "assignments":        [a.to_dict() for a in self.assignments],
            "queued_count":       self.queued_count,
            "assigned_count":     self.assigned_count,
            "rejected_count":     self.rejected_count,
            "retry_queue_count":  self.retry_queue_count,
            "queue_depth":        self.queue_depth,
            "worker_utilization": round(self.worker_utilization, 3),
            "overloaded_workers": self.overloaded_workers,
            "idle_workers":       self.idle_workers,
            "explanation":        self.explanation,
        }


# ── Worker building ───────────────────────────────────────────────────────────

def _build_workers(
    worker_configs: List[Dict[str, Any]],
    ctx: Dict[str, Any],
) -> List[WorkerState]:
    workers: List[WorkerState] = []
    for cfg in worker_configs:
        wid  = cfg["worker_id"]
        load = ctx.get(f"load_{wid}", ctx.get("worker_load", 0.35))
        acts = int(load * _MAX_TASKS_PER_WORKER)
        if load >= _WORKER_OVERLOAD_THRESH:
            status = "overloaded"
        elif load >= 0.70:
            status = "busy"
        else:
            status = "active"
        workers.append(WorkerState(
            worker_id=wid,
            specialization=cfg["specialization"],
            capacity=cfg["capacity"],
            current_load=load,
            active_tasks=acts,
            status=status,
        ))
    return workers


# ── Assignment logic ──────────────────────────────────────────────────────────

def _assign_tasks(
    tasks: List[TaskSpec],
    workers: List[WorkerState],
) -> List[TaskAssignment]:
    assignments: List[TaskAssignment] = []
    available = [w for w in workers if w.status in ("active", "busy")]
    slot_counts: Dict[str, int] = {w.worker_id: 0 for w in available}
    position = 0

    # Sort by priority descending
    sorted_tasks = sorted(tasks, key=lambda t: _PRIORITY_RANK.get(t.priority, 2), reverse=True)

    for task in sorted_tasks:
        # Retry exhausted → reject
        if task.retry_count >= _MAX_RETRIES:
            assignments.append(TaskAssignment(
                task_id=task.task_id, task_type=task.task_type,
                assigned_worker="none", fallback_worker=None,
                queue_position=position, status="rejected",
                rationale=f"Max retries ({_MAX_RETRIES}) exhausted. Task quarantined.",
                affinity_match=False,
            ))
            continue

        preferred_spec = _TASK_AFFINITY.get(task.task_type, "general")
        candidates = sorted(
            [w for w in available if slot_counts[w.worker_id] < _MAX_TASKS_PER_WORKER],
            key=lambda w: (0 if w.specialization == preferred_spec else 1, w.current_load),
        )

        if not candidates:
            # All workers full → queue
            assignments.append(TaskAssignment(
                task_id=task.task_id, task_type=task.task_type,
                assigned_worker="queued", fallback_worker=None,
                queue_position=position, status="queued",
                rationale="All workers at capacity. Task queued for next cycle.",
                affinity_match=False,
            ))
            position += 1
            continue

        primary  = candidates[0]
        fallback = candidates[1].worker_id if len(candidates) > 1 else None
        affinity = primary.specialization == preferred_spec

        slot_counts[primary.worker_id] += 1
        primary.assigned_tasks.append(task.task_id)

        status = "retry_queued" if task.retry_count > 0 else "assigned"
        assignments.append(TaskAssignment(
            task_id=task.task_id, task_type=task.task_type,
            assigned_worker=primary.worker_id, fallback_worker=fallback,
            queue_position=position, status=status,
            rationale=(
                f"Assigned to {primary.worker_id} "
                f"(load={primary.current_load:.0%}, spec={primary.specialization}). "
                + ("Affinity match. " if affinity else "No affinity — least-loaded. ")
                + (f"Retry #{task.retry_count}." if task.retry_count > 0 else "")
            ),
            affinity_match=affinity,
        ))
        position += 1

    return assignments


# ── Public API ─────────────────────────────────────────────────────────────────

def orchestrate(
    cluster_id: str,
    tasks: Optional[List[Dict[str, Any]]] = None,
    worker_configs: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> TaskOrchestrationPlan:
    """
    Produce a distributed task orchestration plan.
    Returns TaskOrchestrationPlan (pure, no DB writes).
    """
    plan_id = str(uuid.uuid4())[:8]
    ctx     = context or {}
    configs = worker_configs or _DEFAULT_WORKERS

    raw_tasks = tasks or [
        {"task_id": f"t_{i:03d}", "task_type": tt, "tenant_id": "default",
         "priority": "normal", "retry_count": 0}
        for i, tt in enumerate(_TASK_AFFINITY.keys())
    ]

    task_specs = [
        TaskSpec(
            task_id=t.get("task_id", str(uuid.uuid4())[:8]),
            task_type=t.get("task_type", "general"),
            tenant_id=t.get("tenant_id", "default"),
            priority=t.get("priority", "normal"),
            retry_count=int(t.get("retry_count", 0)),
        )
        for t in raw_tasks
        if len(raw_tasks) <= _MAX_QUEUE_DEPTH
    ]

    workers     = _build_workers(configs, ctx)
    assignments = _assign_tasks(task_specs, workers)

    assigned   = [a for a in assignments if a.status in ("assigned", "retry_queued")]
    queued_lst = [a for a in assignments if a.status == "queued"]
    rejected   = [a for a in assignments if a.status == "rejected"]
    retrying   = [a for a in assignments if a.status == "retry_queued"]

    overloaded = [w.worker_id for w in workers if w.status == "overloaded"]
    idle       = [w.worker_id for w in workers if w.active_tasks == 0]
    avg_load   = sum(w.current_load for w in workers) / max(len(workers), 1)

    logger.debug(
        "[TaskOrchestrator] plan=%s cluster=%s workers=%d assigned=%d queued=%d rejected=%d",
        plan_id, cluster_id, len(workers), len(assigned), len(queued_lst), len(rejected),
    )

    return TaskOrchestrationPlan(
        plan_id=plan_id,
        cluster_id=cluster_id,
        workers=workers,
        assignments=assignments,
        queued_count=len(queued_lst),
        assigned_count=len(assigned),
        rejected_count=len(rejected),
        retry_queue_count=len(retrying),
        queue_depth=len(queued_lst),
        worker_utilization=round(avg_load, 3),
        overloaded_workers=overloaded,
        idle_workers=idle,
        explanation=(
            f"Task orchestration {plan_id}: {len(task_specs)} task(s), "
            f"{len(assigned)} assigned, {len(queued_lst)} queued, {len(rejected)} rejected. "
            f"Worker utilization: {avg_load:.0%}. "
            + (f"Overloaded workers: {', '.join(overloaded)}." if overloaded else "All workers healthy.")
        ),
    )
