"""
Distributed Cognitive Network Layer — API routes (Phase 14).

GET  /distributed/nodes            — cognitive node topology
GET  /distributed/topology         — full node orchestration plan
GET  /distributed/consensus        — federated strategic consensus
GET  /distributed/workloads        — distributed load balance state
GET  /distributed/shared-memory    — shared memory synchronization
GET  /distributed/network-health   — cognitive mesh + live network health
POST /distributed/rebalance        — trigger distributed rebalancing
GET  /distributed/live-network     — real-time network state (low-latency, no DB)

Safety (Part 11):
  - Node isolation protection: isolated nodes never receive workloads
  - Federation cooldown: _REBALANCE_COOLDOWN_SECONDS between rebalances
  - Anti-cascade synchronization: sync bounded by _MAX_REPLICATIONS_PER_CYCLE
  - Bounded propagation: federated learning capped by _MAX_PROPAGATIONS_PER_CYCLE
  - Confidence-gated federation: nodes below _MIN_NODE_CONFIDENCE excluded
  - Rollback-safe mutations: all topology changes include rollback_info
  - Centralized oversight preserved: force=False by default
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.distributed.nodes import (
    DistributedSession,
    DistributedWorkload,
    FederatedConsensusRecord,
    NetworkEvolutionCycle,
    SharedMemorySnapshot,
)
from app.schemas.distributed.responses import (
    CognitiveMeshOut,
    DistributedLoadBalanceOut,
    FederatedConsensusOut,
    FederatedLearningOut,
    LearningPatternOut,
    LiveNetworkOut,
    MeshPatternOut,
    NetworkEvolutionOut,
    NetworkHealthOut,
    NodeAllocationOut,
    NodeConsensusInputOut,
    NodeConflictOut,
    NodeOrchestrationOut,
    PropagationRecordOut,
    RebalanceOut,
    RebalanceRequest,
    SharedMemorySyncOut,
    SyncOperationOut,
    TopologyMutationOut,
    WorkloadMigrationOut,
    WorkloadRouteOut,
    CognitiveNodeOut,
)
from app.services.distributed import (
    cognitive_mesh,
    distributed_load_balancer,
    federated_consensus,
    federated_learning,
    live_network_state,
    network_evolution,
    node_orchestrator,
    shared_memory,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/distributed", tags=["Distributed"])

# ── Safety constants (Part 11) ────────────────────────────────────────────────
_REBALANCE_COOLDOWN_SECONDS = 120   # 2 min between manual rebalances
_DEFAULT_CLUSTER_ID         = "default_cluster"

# In-memory cooldown tracker (last rebalance timestamp)
_last_rebalance_ts: float = 0.0


# ── Serialization helpers ─────────────────────────────────────────────────────

def _orch_to_out(plan: node_orchestrator.NodeOrchestrationPlan) -> NodeOrchestrationOut:
    return NodeOrchestrationOut(
        plan_id=plan.plan_id,
        cluster_id=plan.cluster_id,
        nodes=[CognitiveNodeOut(**n.to_dict()) for n in plan.nodes],
        routes=[WorkloadRouteOut(**r.to_dict()) for r in plan.routes],
        active_nodes=plan.active_nodes,
        degraded_nodes=plan.degraded_nodes,
        isolated_nodes=plan.isolated_nodes,
        cluster_utilization=plan.cluster_utilization,
        topology_healthy=plan.topology_healthy,
        explanation=plan.explanation,
    )


def _consensus_to_out(c: federated_consensus.FederatedConsensus) -> FederatedConsensusOut:
    return FederatedConsensusOut(
        consensus_id=c.consensus_id,
        cluster_id=c.cluster_id,
        node_inputs=[NodeConsensusInputOut(**n.to_dict()) for n in c.node_inputs],
        federated_directive=c.federated_directive,
        federated_urgency=c.federated_urgency,
        confidence=c.confidence,
        conflicts=[NodeConflictOut(**x.to_dict()) for x in c.conflicts],
        conflict_count=c.conflict_count,
        dominant_node=c.dominant_node,
        contributing_nodes=c.contributing_nodes,
        excluded_nodes=c.excluded_nodes,
        uncertainty_flag=c.uncertainty_flag,
        reconciliation_method=c.reconciliation_method,
        explanation=c.explanation,
    )


def _sync_to_out(s: shared_memory.SharedMemorySync) -> SharedMemorySyncOut:
    return SharedMemorySyncOut(
        sync_id=s.sync_id,
        cluster_id=s.cluster_id,
        sync_version=s.sync_version,
        memories_replicated=s.memories_replicated,
        memories_skipped=s.memories_skipped,
        conflicts_detected=s.conflicts_detected,
        conflicts_resolved=s.conflicts_resolved,
        nodes_synced=s.nodes_synced,
        nodes_needing_resync=s.nodes_needing_resync,
        operations=[SyncOperationOut(**o.to_dict()) for o in s.operations],
        consistency_level=s.consistency_level,
        explanation=s.explanation,
    )


def _balance_to_out(b: distributed_load_balancer.DistributedLoadBalance) -> DistributedLoadBalanceOut:
    return DistributedLoadBalanceOut(
        balance_id=b.balance_id,
        cluster_id=b.cluster_id,
        node_allocations=[NodeAllocationOut(**a.to_dict()) for a in b.node_allocations],
        migrations=[WorkloadMigrationOut(**m.to_dict()) for m in b.migrations],
        cluster_utilization=b.cluster_utilization,
        overloaded_nodes=b.overloaded_nodes,
        receiver_nodes=b.receiver_nodes,
        balance_achieved=b.balance_achieved,
        explanation=b.explanation,
    )


def _mesh_to_out(m: cognitive_mesh.CognitiveMeshCoordination) -> CognitiveMeshOut:
    return CognitiveMeshOut(
        mesh_id=m.mesh_id,
        cluster_id=m.cluster_id,
        patterns=[MeshPatternOut(**p.to_dict()) for p in m.patterns],
        synergies=[MeshPatternOut(**p.to_dict()) for p in m.synergies],
        conflicts=[MeshPatternOut(**p.to_dict()) for p in m.conflicts],
        mesh_coherence=m.mesh_coherence,
        opportunity_score=m.opportunity_score,
        top_pattern_id=m.top_pattern_id,
        active_nodes=m.active_nodes,
        explanation=m.explanation,
    )


def _learning_to_out(l: federated_learning.FederatedLearning) -> FederatedLearningOut:
    return FederatedLearningOut(
        learning_id=l.learning_id,
        cluster_id=l.cluster_id,
        propagated_patterns=[LearningPatternOut(**p.to_dict()) for p in l.propagated_patterns],
        blocked_patterns=[LearningPatternOut(**p.to_dict()) for p in l.blocked_patterns],
        propagation_records=[PropagationRecordOut(**r.to_dict()) for r in l.propagation_records],
        nodes_updated=l.nodes_updated,
        propagation_count=l.propagation_count,
        blocked_count=l.blocked_count,
        cluster_learning_score=l.cluster_learning_score,
        explanation=l.explanation,
    )


def _evo_to_out(e: network_evolution.NetworkEvolutionPlan) -> NetworkEvolutionOut:
    return NetworkEvolutionOut(
        evolution_id=e.evolution_id,
        cluster_id=e.cluster_id,
        current_topology=e.current_topology,
        proposed_topology=e.proposed_topology,
        mutations=[TopologyMutationOut(**m.to_dict()) for m in e.mutations],
        total_efficiency_gain=e.total_efficiency_gain,
        applied_mutations=e.applied_mutations,
        suppressed_mutations=e.suppressed_mutations,
        topology_stable=e.topology_stable,
        rollback_available=e.rollback_available,
        confidence=e.confidence,
        explanation=e.explanation,
    )


def _live_to_out(s: live_network_state.NetworkSnapshot) -> LiveNetworkOut:
    d = s.to_dict()
    return LiveNetworkOut(**d)


def _default_ctx(cluster_id: str) -> Dict[str, Any]:
    return {
        "cluster_id":      cluster_id,
        "health_score":    1.0,
        "urgency":         "low",
        "base_confidence": 0.60,
    }


# ── GET /distributed/nodes ────────────────────────────────────────────────────

@router.get("/nodes", response_model=NodeOrchestrationOut)
async def get_nodes(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
):
    """
    Return the current cognitive node topology.
    Shows all nodes with their health, load, status, and specialization.
    """
    ctx  = _default_ctx(cluster_id)
    plan = node_orchestrator.orchestrate(cluster_id=cluster_id, context=ctx)

    await live_network_state.apply("node_topology", {
        "cluster_id":          cluster_id,
        "active_nodes":        plan.active_nodes,
        "degraded_nodes":      plan.degraded_nodes,
        "isolated_nodes":      plan.isolated_nodes,
        "total_node_count":    len(plan.nodes),
        "topology_healthy":    plan.topology_healthy,
        "cluster_utilization": plan.cluster_utilization,
        "overloaded_nodes":    [n.node_id for n in plan.nodes if n.is_overloaded],
    })

    return _orch_to_out(plan)


# ── GET /distributed/topology ─────────────────────────────────────────────────

@router.get("/topology", response_model=NodeOrchestrationOut)
async def get_topology(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    db: AsyncSession = Depends(get_db),
):
    """
    Return the full distributed node orchestration plan with workload routing.
    Persists session record to DB.
    """
    ctx  = _default_ctx(cluster_id)
    plan = node_orchestrator.orchestrate(cluster_id=cluster_id, context=ctx)

    # Persist session record
    rec = DistributedSession(
        session_id=plan.plan_id,
        cluster_id=cluster_id,
        active_nodes=plan.active_nodes,
        degraded_nodes=plan.degraded_nodes,
        isolated_nodes=plan.isolated_nodes,
        cluster_utilization=plan.cluster_utilization,
        topology_healthy=plan.topology_healthy,
        federated_directive="maintain",
        federation_confidence=0.0,
        mesh_coherence=0.75,
        sync_version=0,
        explanation=plan.explanation,
        raw_payload=plan.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_network_state.apply("topology_orchestration", {
        "cluster_id":          cluster_id,
        "active_nodes":        plan.active_nodes,
        "degraded_nodes":      plan.degraded_nodes,
        "isolated_nodes":      plan.isolated_nodes,
        "total_node_count":    len(plan.nodes),
        "topology_healthy":    plan.topology_healthy,
        "cluster_utilization": plan.cluster_utilization,
    })

    return _orch_to_out(plan)


# ── GET /distributed/consensus ────────────────────────────────────────────────

@router.get("/consensus", response_model=FederatedConsensusOut)
async def get_consensus(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    db: AsyncSession = Depends(get_db),
):
    """
    Run federated consensus across cognitive nodes.
    Aggregates node directives into a single federated strategic decision.
    Persists record to DB.
    """
    ctx    = _default_ctx(cluster_id)
    result = federated_consensus.federate(cluster_id=cluster_id, context=ctx)

    rec = FederatedConsensusRecord(
        consensus_id=result.consensus_id,
        cluster_id=cluster_id,
        federated_directive=result.federated_directive,
        federated_urgency=result.federated_urgency,
        confidence=result.confidence,
        conflict_count=result.conflict_count,
        dominant_node=result.dominant_node,
        contributing_nodes=result.contributing_nodes,
        excluded_nodes=result.excluded_nodes,
        uncertainty_flag=result.uncertainty_flag,
        node_inputs=[n.to_dict() for n in result.node_inputs],
        conflicts=[c.to_dict() for c in result.conflicts],
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_network_state.apply("federated_consensus", {
        "federated_directive":   result.federated_directive,
        "federated_urgency":     result.federated_urgency,
        "federation_confidence": result.confidence,
        "federated_conflicts":   result.conflict_count,
    })

    return _consensus_to_out(result)


# ── GET /distributed/workloads ────────────────────────────────────────────────

@router.get("/workloads", response_model=DistributedLoadBalanceOut)
async def get_workloads(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    db: AsyncSession = Depends(get_db),
):
    """
    Return the current distributed workload balance across all nodes.
    Identifies overloaded nodes and pending migrations.
    Persists workload record to DB.
    """
    ctx    = _default_ctx(cluster_id)
    result = distributed_load_balancer.balance(cluster_id=cluster_id, context=ctx)

    rec = DistributedWorkload(
        balance_id=result.balance_id,
        cluster_id=cluster_id,
        cluster_utilization=result.cluster_utilization,
        overloaded_nodes=result.overloaded_nodes,
        receiver_nodes=result.receiver_nodes,
        node_allocations=[a.to_dict() for a in result.node_allocations],
        migrations=[m.to_dict() for m in result.migrations],
        balance_achieved=result.balance_achieved,
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_network_state.apply("distributed_workloads", {
        "cluster_utilization": result.cluster_utilization,
        "overloaded_nodes":    result.overloaded_nodes,
        "migrations_pending":  len(result.migrations),
    })

    return _balance_to_out(result)


# ── GET /distributed/shared-memory ────────────────────────────────────────────

@router.get("/shared-memory", response_model=SharedMemorySyncOut)
async def get_shared_memory(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    db: AsyncSession = Depends(get_db),
):
    """
    Run a strategic memory synchronization cycle across the node cluster.
    Returns versioned sync report with conflict resolution details.
    Persists snapshot to DB.
    """
    ctx    = _default_ctx(cluster_id)
    result = shared_memory.synchronize(cluster_id=cluster_id, context=ctx)

    rec = SharedMemorySnapshot(
        sync_id=result.sync_id,
        cluster_id=cluster_id,
        sync_version=result.sync_version,
        memories_replicated=result.memories_replicated,
        memories_skipped=result.memories_skipped,
        conflicts_detected=result.conflicts_detected,
        conflicts_resolved=result.conflicts_resolved,
        nodes_synced=result.nodes_synced,
        nodes_needing_resync=result.nodes_needing_resync,
        consistency_level=result.consistency_level,
        operations=[o.to_dict() for o in result.operations],
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_network_state.apply("shared_memory_sync", {
        "sync_version":        result.sync_version,
        "memories_replicated": result.memories_replicated,
        "nodes_in_sync":       len(result.nodes_synced),
        "nodes_needing_resync": result.nodes_needing_resync,
    })

    return _sync_to_out(result)


# ── GET /distributed/network-health ───────────────────────────────────────────

@router.get("/network-health", response_model=NetworkHealthOut)
async def get_network_health(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
):
    """
    Return combined cognitive mesh coordination + live network health.
    Low-latency: no DB writes. Ideal for dashboards and monitoring.
    """
    ctx   = _default_ctx(cluster_id)
    mesh  = cognitive_mesh.coordinate(cluster_id=cluster_id, context=ctx)
    snap  = live_network_state.current()

    await live_network_state.apply("cognitive_mesh", {
        "mesh_coherence":  mesh.mesh_coherence,
        "mesh_patterns":   len(mesh.patterns),
        "mesh_synergies":  len(mesh.synergies),
        "mesh_conflicts":  len(mesh.conflicts),
    })

    snap = live_network_state.current()

    healthy = (
        snap.topology_healthy
        and not snap.federation_cooldown
        and mesh.mesh_coherence >= 0.60
    )

    return NetworkHealthOut(
        mesh=_mesh_to_out(mesh),
        live=_live_to_out(snap),
        cluster_id=cluster_id,
        healthy=healthy,
        explanation=(
            f"Network health for cluster '{cluster_id}': "
            f"{'HEALTHY' if healthy else 'DEGRADED'}. "
            f"Mesh coherence: {mesh.mesh_coherence:.0%}. "
            f"Active nodes: {len(snap.active_nodes)}. "
            f"Isolated: {len(snap.isolated_nodes)}."
        ),
    )


# ── POST /distributed/rebalance ───────────────────────────────────────────────

@router.post("/rebalance", response_model=RebalanceOut)
async def rebalance(
    req: RebalanceRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Trigger a full distributed rebalancing cycle:
      1. Re-orchestrate node topology
      2. Rebalance workload distribution
      3. Propose network topology evolution

    Safety: 2-minute cooldown between rebalances unless force=True.
    force=True bypasses cooldown but NOT safety bounds or isolation protection.
    """
    global _last_rebalance_ts

    cluster_id = req.cluster_id or _DEFAULT_CLUSTER_ID

    # ── Safety gate: cooldown ─────────────────────────────────────────────────
    if not req.force:
        elapsed = time.time() - _last_rebalance_ts
        if elapsed < _REBALANCE_COOLDOWN_SECONDS:
            remaining = int(_REBALANCE_COOLDOWN_SECONDS - elapsed)
            raise HTTPException(
                status_code=429,
                detail=(
                    f"Rebalance cooldown active. {remaining}s remaining. "
                    "Use force=true to bypass cooldown (safety bounds still enforced)."
                ),
            )

    ctx = req.context or _default_ctx(cluster_id)

    # ── Run all three coordination engines ────────────────────────────────────
    orch  = node_orchestrator.orchestrate(cluster_id=cluster_id, context=ctx)
    bal   = distributed_load_balancer.balance(cluster_id=cluster_id, context=ctx)
    evo   = network_evolution.evolve(
        cluster_id=cluster_id,
        current_topology=orch.active_nodes,
        context={
            **ctx,
            "cluster_utilization": bal.cluster_utilization,
            "overloaded_nodes":    bal.overloaded_nodes,
            "degraded_nodes":      orch.degraded_nodes,
            "isolated_nodes":      orch.isolated_nodes,
        },
    )

    # ── Persist workload record ───────────────────────────────────────────────
    wl_rec = DistributedWorkload(
        balance_id=bal.balance_id,
        cluster_id=cluster_id,
        cluster_utilization=bal.cluster_utilization,
        overloaded_nodes=bal.overloaded_nodes,
        receiver_nodes=bal.receiver_nodes,
        node_allocations=[a.to_dict() for a in bal.node_allocations],
        migrations=[m.to_dict() for m in bal.migrations],
        balance_achieved=bal.balance_achieved,
        explanation=bal.explanation,
        raw_payload=bal.to_dict(),
    )
    db.add(wl_rec)

    # ── Persist evolution record ──────────────────────────────────────────────
    evo_rec = NetworkEvolutionCycle(
        evolution_id=evo.evolution_id,
        cluster_id=cluster_id,
        current_topology=evo.current_topology,
        proposed_topology=evo.proposed_topology,
        mutations=[m.to_dict() for m in evo.mutations],
        total_efficiency_gain=evo.total_efficiency_gain,
        applied_mutations=evo.applied_mutations,
        suppressed_mutations=evo.suppressed_mutations,
        topology_stable=evo.topology_stable,
        confidence=evo.confidence,
        explanation=evo.explanation,
        raw_payload=evo.to_dict(),
    )
    db.add(evo_rec)
    await db.commit()

    # ── Engage cooldown ───────────────────────────────────────────────────────
    _last_rebalance_ts = time.time()

    # ── Update live state ─────────────────────────────────────────────────────
    await live_network_state.apply("rebalance", {
        "cluster_id":           cluster_id,
        "active_nodes":         orch.active_nodes,
        "degraded_nodes":       orch.degraded_nodes,
        "isolated_nodes":       orch.isolated_nodes,
        "total_node_count":     len(orch.nodes),
        "topology_healthy":     orch.topology_healthy,
        "cluster_utilization":  bal.cluster_utilization,
        "overloaded_nodes":     bal.overloaded_nodes,
        "migrations_pending":   len(bal.migrations),
        "topology_stable":      evo.topology_stable,
        "evolution_mutations":  evo.applied_mutations,
        "federation_cooldown":  True,
    })

    snap = live_network_state.current()

    return RebalanceOut(
        orchestration=_orch_to_out(orch),
        balance=_balance_to_out(bal),
        evolution=_evo_to_out(evo),
        cluster_id=cluster_id,
        rebalance_applied=True,
        cooldown_applied=True,
        explanation=(
            f"Distributed rebalance complete for cluster '{cluster_id}'. "
            f"Topology: {len(orch.active_nodes)} active, {len(orch.isolated_nodes)} isolated. "
            f"Load balance: {'achieved' if bal.balance_achieved else 'partial'} "
            f"({len(bal.migrations)} migration(s)). "
            f"Evolution: {evo.applied_mutations} mutation(s) proposed "
            f"({evo.total_efficiency_gain:.0%} est. gain). "
            f"Cooldown engaged for {_REBALANCE_COOLDOWN_SECONDS}s."
        ),
    )


# ── GET /distributed/live-network ─────────────────────────────────────────────

@router.get("/live-network", response_model=LiveNetworkOut)
async def get_live_network():
    """
    Return the real-time distributed network state snapshot.
    Low-latency: reads from in-memory state engine, no DB access.
    """
    snap = live_network_state.current()
    return _live_to_out(snap)
