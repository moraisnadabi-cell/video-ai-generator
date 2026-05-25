"""
Live Infrastructure State Engine — real-time production infrastructure state tracker.

Maintains an in-memory snapshot of the current platform infrastructure state,
updated by all infrastructure coordination events. Exposes low-latency reads
for API endpoints and monitoring dashboards.

Design:
  - Stateful singleton: LiveInfrastructureEngine (module-level instance)
  - Thread-safe: asyncio.Lock for all mutations
  - Staleness detection: state older than TTL is flagged
  - Operational observability: worker health, deployment topology, resilience all in one
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_STATE_TTL_SECONDS  = 300      # 5 min staleness threshold
_MAX_UPDATE_HISTORY = 50


@dataclass
class InfrastructureSnapshot:
    snapshot_id: str
    cluster_id:  Optional[str]

    # Task orchestration
    active_workers:        int = 0
    worker_utilization:    float = 0.0
    overloaded_workers:    List[str] = field(default_factory=list)
    queue_depth:           int = 0
    tasks_assigned:        int = 0
    tasks_queued:          int = 0
    tasks_rejected:        int = 0

    # Observability
    health_grade:          str = "A"
    overall_health:        float = 1.0
    alert_level:           str = "ok"
    p95_latency_ms:        float = 0.0
    error_rate:            float = 0.0
    anomaly_count:         int = 0

    # Cache
    cache_hit_rate:        float = 0.0
    cache_entries:         int = 0
    cache_backend:         str = "memory"
    cache_backpressure:    bool = False

    # Resilience
    overall_resilience:    float = 1.0
    open_circuits:         List[str] = field(default_factory=list)
    half_open_circuits:    List[str] = field(default_factory=list)
    cascade_risk:          str = "low"
    infrastructure_stable: bool = True

    # Tenant
    active_tenants:        int = 0
    throttled_tenants:     int = 0
    isolated_tenants:      int = 0

    # Deployment
    deployment_health:     str = "healthy"
    healthy_services:      List[str] = field(default_factory=list)
    deploying_services:    List[str] = field(default_factory=list)
    failed_services:       List[str] = field(default_factory=list)
    readiness_score:       float = 1.0

    # Events
    event_buffer_depth:    int = 0
    events_published:      int = 0
    backpressure_active:   bool = False

    # Meta
    overall_confidence:    float = 0.0
    explanation:           str = ""
    updated_at:            float = field(default_factory=time.time)
    is_stale:              bool = False
    source_layers:         List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "snapshot_id":          self.snapshot_id,
            "cluster_id":           self.cluster_id,
            "active_workers":       self.active_workers,
            "worker_utilization":   round(self.worker_utilization, 3),
            "overloaded_workers":   self.overloaded_workers,
            "queue_depth":          self.queue_depth,
            "tasks_assigned":       self.tasks_assigned,
            "tasks_queued":         self.tasks_queued,
            "tasks_rejected":       self.tasks_rejected,
            "health_grade":         self.health_grade,
            "overall_health":       round(self.overall_health, 3),
            "alert_level":          self.alert_level,
            "p95_latency_ms":       round(self.p95_latency_ms, 1),
            "error_rate":           round(self.error_rate, 4),
            "anomaly_count":        self.anomaly_count,
            "cache_hit_rate":       round(self.cache_hit_rate, 3),
            "cache_entries":        self.cache_entries,
            "cache_backend":        self.cache_backend,
            "cache_backpressure":   self.cache_backpressure,
            "overall_resilience":   round(self.overall_resilience, 3),
            "open_circuits":        self.open_circuits,
            "half_open_circuits":   self.half_open_circuits,
            "cascade_risk":         self.cascade_risk,
            "infrastructure_stable": self.infrastructure_stable,
            "active_tenants":       self.active_tenants,
            "throttled_tenants":    self.throttled_tenants,
            "isolated_tenants":     self.isolated_tenants,
            "deployment_health":    self.deployment_health,
            "healthy_services":     self.healthy_services,
            "deploying_services":   self.deploying_services,
            "failed_services":      self.failed_services,
            "readiness_score":      round(self.readiness_score, 3),
            "event_buffer_depth":   self.event_buffer_depth,
            "events_published":     self.events_published,
            "backpressure_active":  self.backpressure_active,
            "overall_confidence":   round(self.overall_confidence, 3),
            "explanation":          self.explanation,
            "updated_at":           datetime.fromtimestamp(self.updated_at, tz=timezone.utc).isoformat(),
            "is_stale":             self.is_stale,
            "source_layers":        self.source_layers,
        }


class LiveInfrastructureEngine:
    """In-memory live infrastructure state with async-safe mutations."""

    def __init__(self) -> None:
        self._state   = InfrastructureSnapshot(snapshot_id="initial", cluster_id=None)
        self._lock    = asyncio.Lock()
        self._history: list = []
        self._counter = 0

    def _new_snap_id(self) -> str:
        self._counter += 1
        return f"isnap_{self._counter:04d}"

    async def update(self, source: str, updates: Dict[str, Any]) -> InfrastructureSnapshot:
        async with self._lock:
            for field_name, new_val in updates.items():
                if hasattr(self._state, field_name):
                    self._history.append({
                        "source": source, "field": field_name,
                        "new_value": str(new_val)[:80],
                        "ts": time.time(),
                    })
                    setattr(self._state, field_name, new_val)

            if source not in self._state.source_layers:
                self._state.source_layers.append(source)

            self._state.snapshot_id = self._new_snap_id()
            self._state.updated_at  = time.time()
            self._state.is_stale    = False

            if len(self._history) > _MAX_UPDATE_HISTORY:
                self._history = self._history[-_MAX_UPDATE_HISTORY:]

            logger.debug("[LiveInfra] update source=%s snap=%s", source, self._state.snapshot_id)
            return self._state

    def snapshot(self) -> InfrastructureSnapshot:
        age = time.time() - self._state.updated_at
        self._state.is_stale = age > _STATE_TTL_SECONDS
        return self._state

    def history(self, limit: int = 20) -> List[Dict[str, Any]]:
        return self._history[-limit:]

    def reset(self, cluster_id: Optional[str] = None) -> None:
        self._state = InfrastructureSnapshot(
            snapshot_id=self._new_snap_id(),
            cluster_id=cluster_id,
        )
        self._history.clear()
        logger.info("[LiveInfra] reset for cluster=%s", cluster_id)


# ── Module-level singleton ─────────────────────────────────────────────────────

_engine: Optional[LiveInfrastructureEngine] = None


def get_engine() -> LiveInfrastructureEngine:
    global _engine
    if _engine is None:
        _engine = LiveInfrastructureEngine()
    return _engine


async def apply(source: str, updates: Dict[str, Any]) -> InfrastructureSnapshot:
    return await get_engine().update(source, updates)


def current() -> InfrastructureSnapshot:
    return get_engine().snapshot()
