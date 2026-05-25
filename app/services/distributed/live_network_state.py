"""
Live Network State Engine — real-time distributed network state tracker.

Maintains an in-memory snapshot of the current cognitive network state,
updated by distributed coordination events. Exposes low-latency reads
for API endpoints and the network coordinator.

Design:
  - Stateful singleton: LiveNetworkEngine (module-level instance)
  - Thread-safe: asyncio.Lock for all mutations
  - Staleness detection: state older than TTL is flagged
  - Distributed visibility: node health and topology always current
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
_MAX_UPDATE_HISTORY = 40


@dataclass
class NetworkSnapshot:
    snapshot_id:           str
    cluster_id:            Optional[str]

    # Topology
    active_nodes:          List[str] = field(default_factory=list)
    degraded_nodes:        List[str] = field(default_factory=list)
    isolated_nodes:        List[str] = field(default_factory=list)
    total_node_count:      int = 0
    topology_healthy:      bool = True

    # Load
    cluster_utilization:   float = 0.0
    overloaded_nodes:      List[str] = field(default_factory=list)
    migrations_pending:    int = 0

    # Consensus
    federated_directive:   str = "maintain"
    federated_urgency:     str = "low"
    federation_confidence: float = 0.0
    federated_conflicts:   int = 0

    # Memory sync
    sync_version:          int = 0
    memories_replicated:   int = 0
    nodes_in_sync:         int = 0
    nodes_needing_resync:  List[str] = field(default_factory=list)

    # Mesh
    mesh_coherence:        float = 0.75
    mesh_patterns:         int = 0
    mesh_synergies:        int = 0
    mesh_conflicts:        int = 0

    # Learning
    cluster_learning_score: float = 0.0
    propagated_patterns:    int = 0
    blocked_patterns:       int = 0

    # Network evolution
    topology_stable:       bool = True
    evolution_mutations:   int = 0

    # Safety
    federation_cooldown:   bool = False

    # Meta
    overall_confidence:    float = 0.0
    explanation:           str = ""

    updated_at:            float = field(default_factory=time.time)
    is_stale:              bool = False
    source_layers:         List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "snapshot_id":           self.snapshot_id,
            "cluster_id":            self.cluster_id,
            "active_nodes":          self.active_nodes,
            "degraded_nodes":        self.degraded_nodes,
            "isolated_nodes":        self.isolated_nodes,
            "total_node_count":      self.total_node_count,
            "topology_healthy":      self.topology_healthy,
            "cluster_utilization":   round(self.cluster_utilization, 3),
            "overloaded_nodes":      self.overloaded_nodes,
            "migrations_pending":    self.migrations_pending,
            "federated_directive":   self.federated_directive,
            "federated_urgency":     self.federated_urgency,
            "federation_confidence": round(self.federation_confidence, 3),
            "federated_conflicts":   self.federated_conflicts,
            "sync_version":          self.sync_version,
            "memories_replicated":   self.memories_replicated,
            "nodes_in_sync":         self.nodes_in_sync,
            "nodes_needing_resync":  self.nodes_needing_resync,
            "mesh_coherence":        round(self.mesh_coherence, 3),
            "mesh_patterns":         self.mesh_patterns,
            "mesh_synergies":        self.mesh_synergies,
            "mesh_conflicts":        self.mesh_conflicts,
            "cluster_learning_score": round(self.cluster_learning_score, 3),
            "propagated_patterns":   self.propagated_patterns,
            "blocked_patterns":      self.blocked_patterns,
            "topology_stable":       self.topology_stable,
            "evolution_mutations":   self.evolution_mutations,
            "federation_cooldown":   self.federation_cooldown,
            "overall_confidence":    round(self.overall_confidence, 3),
            "explanation":           self.explanation,
            "updated_at":            datetime.fromtimestamp(self.updated_at, tz=timezone.utc).isoformat(),
            "is_stale":              self.is_stale,
            "source_layers":         self.source_layers,
        }


class LiveNetworkEngine:
    """In-memory live distributed network state with async-safe mutations."""

    def __init__(self) -> None:
        self._state: NetworkSnapshot = NetworkSnapshot(
            snapshot_id="initial",
            cluster_id=None,
        )
        self._lock    = asyncio.Lock()
        self._history: list = []
        self._counter = 0

    def _new_snap_id(self) -> str:
        self._counter += 1
        return f"nsnap_{self._counter:04d}"

    async def update(self, source: str, updates: Dict[str, Any]) -> NetworkSnapshot:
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

            logger.debug("[LiveNetwork] update source=%s snap=%s", source, self._state.snapshot_id)
            return self._state

    def snapshot(self) -> NetworkSnapshot:
        age = time.time() - self._state.updated_at
        self._state.is_stale = age > _STATE_TTL_SECONDS
        return self._state

    def history(self, limit: int = 20) -> List[Dict[str, Any]]:
        return self._history[-limit:]

    def reset(self, cluster_id: Optional[str] = None) -> None:
        self._state = NetworkSnapshot(
            snapshot_id=self._new_snap_id(),
            cluster_id=cluster_id,
        )
        self._history.clear()
        logger.info("[LiveNetwork] reset for cluster=%s", cluster_id)


# ── Module-level singleton ─────────────────────────────────────────────────────

_engine: Optional[LiveNetworkEngine] = None


def get_engine() -> LiveNetworkEngine:
    global _engine
    if _engine is None:
        _engine = LiveNetworkEngine()
    return _engine


async def apply(source: str, updates: Dict[str, Any]) -> NetworkSnapshot:
    return await get_engine().update(source, updates)


def current() -> NetworkSnapshot:
    return get_engine().snapshot()
