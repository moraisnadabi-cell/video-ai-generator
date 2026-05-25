"""
Shared Memory Synchronization — distributed strategic memory coordinator.

Synchronizes high-value intelligence signals across cognitive nodes with
versioned, conflict-aware replication and eventual consistency guarantees.

Design:
  - Pure function: no DB access
  - Versioned: every sync operation increments a monotonic version counter
  - Conflict-aware: divergent memory states are detected and resolved
  - Bounded: max memories replicated per cycle is capped
  - Explainable: each replication decision is reasoned
  - Eventual consistency: nodes converge over multiple sync cycles
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_REPLICATIONS_PER_CYCLE = 20    # bounded propagation (Part 11)
_MIN_SIGNAL_CONFIDENCE      = 0.45  # only replicate high-confidence memories
_MAX_VERSION_LAG            = 5     # nodes lagging > this many versions need full resync
_CONFLICT_RESOLUTION        = "source_wins"  # source node always wins on conflict


@dataclass
class MemoryRecord:
    memory_id:    str
    signal_type:  str      # pattern | alert | trend | opportunity | risk
    content:      str
    confidence:   float
    source_node:  str
    version:      int
    replicated_to: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "memory_id":    self.memory_id,
            "signal_type":  self.signal_type,
            "content":      self.content,
            "confidence":   round(self.confidence, 3),
            "source_node":  self.source_node,
            "version":      self.version,
            "replicated_to": self.replicated_to,
        }


@dataclass
class SyncOperation:
    op_id:        str
    op_type:      str       # replicate | skip | conflict_resolve | full_resync
    memory_id:    str
    source_node:  str
    target_nodes: List[str]
    rationale:    str
    success:      bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "op_id":        self.op_id,
            "op_type":      self.op_type,
            "memory_id":    self.memory_id,
            "source_node":  self.source_node,
            "target_nodes": self.target_nodes,
            "rationale":    self.rationale,
            "success":      self.success,
        }


@dataclass
class SharedMemorySync:
    sync_id:             str
    cluster_id:          str
    sync_version:        int
    memories_replicated: int
    memories_skipped:    int
    conflicts_detected:  int
    conflicts_resolved:  int
    nodes_synced:        List[str]
    nodes_needing_resync: List[str]
    operations:          List[SyncOperation] = field(default_factory=list)
    consistency_level:   str = "eventual"    # eventual | strong
    explanation:         str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sync_id":             self.sync_id,
            "cluster_id":          self.cluster_id,
            "sync_version":        self.sync_version,
            "memories_replicated": self.memories_replicated,
            "memories_skipped":    self.memories_skipped,
            "conflicts_detected":  self.conflicts_detected,
            "conflicts_resolved":  self.conflicts_resolved,
            "nodes_synced":        self.nodes_synced,
            "nodes_needing_resync": self.nodes_needing_resync,
            "operations":          [o.to_dict() for o in self.operations],
            "consistency_level":   self.consistency_level,
            "explanation":         self.explanation,
        }


# ── Default simulated memories ────────────────────────────────────────────────

_DEFAULT_MEMORIES: List[Dict[str, Any]] = [
    {"memory_id": "mem_001", "signal_type": "pattern",     "content": "Hook saturation detected across feed",
     "confidence": 0.80, "source_node": "node_alpha", "version": 3},
    {"memory_id": "mem_002", "signal_type": "trend",       "content": "Audience retention improving +12%",
     "confidence": 0.75, "source_node": "node_gamma", "version": 2},
    {"memory_id": "mem_003", "signal_type": "opportunity", "content": "Viral window opening — high momentum",
     "confidence": 0.70, "source_node": "node_alpha", "version": 3},
    {"memory_id": "mem_004", "signal_type": "risk",        "content": "API rate pressure on TikTok endpoint",
     "confidence": 0.65, "source_node": "node_delta", "version": 1},
    {"memory_id": "mem_005", "signal_type": "alert",       "content": "Strategy divergence between nodes",
     "confidence": 0.60, "source_node": "node_beta",  "version": 2},
]

_op_counter = 0

def _oid() -> str:
    global _op_counter
    _op_counter += 1
    return f"so_{_op_counter:04d}"


def _build_operations(
    memories: List[Dict[str, Any]],
    active_nodes: List[str],
    current_version: int,
    node_versions: Dict[str, int],
) -> tuple[List[SyncOperation], int, int, int, int]:
    ops: List[SyncOperation] = []
    replicated = skipped = conflicts = resolved = 0

    for mem_raw in memories[:_MAX_REPLICATIONS_PER_CYCLE]:
        mem_conf    = float(mem_raw.get("confidence", 0.50))
        mem_version = int(mem_raw.get("version", 1))
        source      = mem_raw.get("source_node", "unknown")
        memory_id   = mem_raw.get("memory_id", str(uuid.uuid4())[:8])

        if mem_conf < _MIN_SIGNAL_CONFIDENCE:
            skipped += 1
            ops.append(SyncOperation(
                op_id=_oid(), op_type="skip",
                memory_id=memory_id, source_node=source,
                target_nodes=[], success=True,
                rationale=f"Confidence {mem_conf:.0%} < threshold {_MIN_SIGNAL_CONFIDENCE:.0%}. Skipped.",
            ))
            continue

        targets: List[str] = []
        for node in active_nodes:
            if node == source:
                continue
            node_ver = node_versions.get(node, 0)
            if mem_version > node_ver:
                if mem_version - node_ver > _MAX_VERSION_LAG:
                    # Full resync needed for this node — tracked separately
                    continue
                targets.append(node)

        if not targets:
            skipped += 1
            continue

        # Check for conflict: if any target has a newer version
        conflict_targets = [
            n for n in targets if node_versions.get(n, 0) > current_version
        ]
        if conflict_targets:
            conflicts += len(conflict_targets)
            resolved  += len(conflict_targets)
            ops.append(SyncOperation(
                op_id=_oid(), op_type="conflict_resolve",
                memory_id=memory_id, source_node=source,
                target_nodes=conflict_targets, success=True,
                rationale=(
                    f"Version conflict on {memory_id}: source wins ({_CONFLICT_RESOLUTION}). "
                    f"Overwriting {len(conflict_targets)} node(s)."
                ),
            ))

        replicated += 1
        ops.append(SyncOperation(
            op_id=_oid(), op_type="replicate",
            memory_id=memory_id, source_node=source,
            target_nodes=targets, success=True,
            rationale=(
                f"Replicating {memory_id} (v{mem_version}, conf={mem_conf:.0%}) "
                f"to {len(targets)} node(s)."
            ),
        ))

    return ops, replicated, skipped, conflicts, resolved


# ── Public API ─────────────────────────────────────────────────────────────────

def synchronize(
    cluster_id: str,
    active_nodes: Optional[List[str]] = None,
    memories: Optional[List[Dict[str, Any]]] = None,
    current_version: int = 1,
    node_versions: Optional[Dict[str, int]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> SharedMemorySync:
    """
    Synchronize strategic memories across the cognitive node cluster.
    Returns SharedMemorySync (pure, no DB writes).

    Args:
        active_nodes: list of node IDs currently in the cluster
        memories:     list of memory records to synchronize
        current_version: cluster-wide memory version baseline
        node_versions: per-node version numbers (to detect lag)
    """
    sync_id = str(uuid.uuid4())[:8]
    nodes    = active_nodes or ["node_alpha", "node_beta", "node_gamma", "node_delta"]
    mems     = memories or _DEFAULT_MEMORIES
    n_vers   = node_versions or {n: current_version - 1 for n in nodes}
    next_ver = current_version + 1

    ops, replicated, skipped, conflicts, resolved = _build_operations(
        mems, nodes, current_version, n_vers,
    )

    # Identify nodes needing full resync (version lag too large)
    resync_needed = [
        n for n in nodes
        if current_version - n_vers.get(n, current_version) > _MAX_VERSION_LAG
    ]
    synced = [n for n in nodes if n not in resync_needed]

    logger.debug(
        "[SharedMemory] sync=%s cluster=%s replicated=%d skipped=%d conflicts=%d resync_needed=%d",
        sync_id, cluster_id, replicated, skipped, conflicts, len(resync_needed),
    )

    return SharedMemorySync(
        sync_id=sync_id,
        cluster_id=cluster_id,
        sync_version=next_ver,
        memories_replicated=replicated,
        memories_skipped=skipped,
        conflicts_detected=conflicts,
        conflicts_resolved=resolved,
        nodes_synced=synced,
        nodes_needing_resync=resync_needed,
        operations=ops,
        consistency_level="strong" if not resync_needed else "eventual",
        explanation=(
            f"Memory sync {sync_id} (v{current_version}→{next_ver}): "
            f"{replicated} replicated, {skipped} skipped, "
            f"{conflicts} conflict(s) resolved. "
            f"{len(synced)}/{len(nodes)} nodes in sync. "
            + (f"{len(resync_needed)} node(s) need full resync." if resync_needed else
               "All nodes synchronized.")
        ),
    )
