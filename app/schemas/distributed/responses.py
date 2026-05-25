"""
Pydantic response schemas for Phase 14 — Distributed Cognitive Network Layer.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Node Orchestrator schemas ─────────────────────────────────────────────────

class CognitiveNodeOut(BaseModel):
    node_id: str
    specialization: str
    region: str
    capacity: float
    current_load: float
    health_score: float
    status: str
    assigned_workloads: List[str]
    is_overloaded: bool


class WorkloadRouteOut(BaseModel):
    workload_id: str
    workload_type: str
    assigned_node: str
    fallback_node: Optional[str]
    rationale: str
    affinity_match: bool


class NodeOrchestrationOut(BaseModel):
    plan_id: str
    cluster_id: str
    nodes: List[CognitiveNodeOut]
    routes: List[WorkloadRouteOut]
    active_nodes: List[str]
    degraded_nodes: List[str]
    isolated_nodes: List[str]
    cluster_utilization: float
    topology_healthy: bool
    explanation: str


# ── Federated Consensus schemas ───────────────────────────────────────────────

class NodeConsensusInputOut(BaseModel):
    node_id: str
    directive: str
    urgency: str
    confidence: float
    health: float
    key_signal: str
    weight: float


class NodeConflictOut(BaseModel):
    conflict_id: str
    nodes: List[str]
    divergence: str
    resolution: str
    winner_node: str
    rationale: str


class FederatedConsensusOut(BaseModel):
    consensus_id: str
    cluster_id: str
    node_inputs: List[NodeConsensusInputOut]
    federated_directive: str
    federated_urgency: str
    confidence: float
    conflicts: List[NodeConflictOut]
    conflict_count: int
    dominant_node: Optional[str]
    contributing_nodes: List[str]
    excluded_nodes: List[str]
    uncertainty_flag: bool
    reconciliation_method: str
    explanation: str


# ── Shared Memory Sync schemas ────────────────────────────────────────────────

class SyncOperationOut(BaseModel):
    op_id: str
    op_type: str
    memory_id: str
    source_node: str
    target_nodes: List[str]
    rationale: str
    success: bool


class SharedMemorySyncOut(BaseModel):
    sync_id: str
    cluster_id: str
    sync_version: int
    memories_replicated: int
    memories_skipped: int
    conflicts_detected: int
    conflicts_resolved: int
    nodes_synced: List[str]
    nodes_needing_resync: List[str]
    operations: List[SyncOperationOut]
    consistency_level: str
    explanation: str


# ── Distributed Load Balancer schemas ─────────────────────────────────────────

class NodeAllocationOut(BaseModel):
    node_id: str
    current_load: float
    allocated_pct: float
    tasks_assigned: int
    tasks_migrated_away: int
    tasks_migrated_in: int
    is_overloaded: bool
    is_receiver: bool


class WorkloadMigrationOut(BaseModel):
    migration_id: str
    task_type: str
    from_node: str
    to_node: str
    rationale: str


class DistributedLoadBalanceOut(BaseModel):
    balance_id: str
    cluster_id: str
    node_allocations: List[NodeAllocationOut]
    migrations: List[WorkloadMigrationOut]
    cluster_utilization: float
    overloaded_nodes: List[str]
    receiver_nodes: List[str]
    balance_achieved: bool
    explanation: str


# ── Cognitive Mesh schemas ────────────────────────────────────────────────────

class MeshPatternOut(BaseModel):
    pattern_id: str
    pattern_type: str
    involved_nodes: List[str]
    title: str
    description: str
    confidence: float
    impact: float
    action: str
    derivation: str


class CognitiveMeshOut(BaseModel):
    mesh_id: str
    cluster_id: str
    patterns: List[MeshPatternOut]
    synergies: List[MeshPatternOut]
    conflicts: List[MeshPatternOut]
    mesh_coherence: float
    opportunity_score: float
    top_pattern_id: Optional[str]
    active_nodes: List[str]
    explanation: str


# ── Federated Learning schemas ────────────────────────────────────────────────

class LearningPatternOut(BaseModel):
    pattern_id: str
    pattern_name: str
    source_node: str
    confidence: float
    success_rate: float
    description: str
    applicable_to: List[str]


class PropagationRecordOut(BaseModel):
    prop_id: str
    pattern_id: str
    pattern_name: str
    from_node: str
    to_nodes: List[str]
    rationale: str
    blocked: bool
    block_reason: str


class FederatedLearningOut(BaseModel):
    learning_id: str
    cluster_id: str
    propagated_patterns: List[LearningPatternOut]
    blocked_patterns: List[LearningPatternOut]
    propagation_records: List[PropagationRecordOut]
    nodes_updated: List[str]
    propagation_count: int
    blocked_count: int
    cluster_learning_score: float
    explanation: str


# ── Network Evolution schemas ─────────────────────────────────────────────────

class TopologyMutationOut(BaseModel):
    mutation_id: str
    mutation_type: str
    target_node: str
    description: str
    efficiency_gain: float
    rationale: str
    safe_to_apply: bool
    rollback_info: str


class NetworkEvolutionOut(BaseModel):
    evolution_id: str
    cluster_id: str
    current_topology: List[str]
    proposed_topology: List[str]
    mutations: List[TopologyMutationOut]
    total_efficiency_gain: float
    applied_mutations: int
    suppressed_mutations: int
    topology_stable: bool
    rollback_available: bool
    confidence: float
    explanation: str


# ── Live Network State schemas ────────────────────────────────────────────────

class LiveNetworkOut(BaseModel):
    snapshot_id: str
    cluster_id: Optional[str]
    active_nodes: List[str]
    degraded_nodes: List[str]
    isolated_nodes: List[str]
    total_node_count: int
    topology_healthy: bool
    cluster_utilization: float
    overloaded_nodes: List[str]
    migrations_pending: int
    federated_directive: str
    federated_urgency: str
    federation_confidence: float
    federated_conflicts: int
    sync_version: int
    memories_replicated: int
    nodes_in_sync: int
    nodes_needing_resync: List[str]
    mesh_coherence: float
    mesh_patterns: int
    mesh_synergies: int
    mesh_conflicts: int
    cluster_learning_score: float
    propagated_patterns: int
    blocked_patterns: int
    topology_stable: bool
    evolution_mutations: int
    federation_cooldown: bool
    overall_confidence: float
    explanation: str
    updated_at: str
    is_stale: bool
    source_layers: List[str]


# ── Composite schemas ─────────────────────────────────────────────────────────

class NetworkHealthOut(BaseModel):
    mesh: CognitiveMeshOut
    live: LiveNetworkOut
    cluster_id: str
    healthy: bool
    explanation: str


class RebalanceRequest(BaseModel):
    cluster_id: str = "default_cluster"
    force: bool = False
    context: Optional[Dict[str, Any]] = None


class RebalanceOut(BaseModel):
    orchestration: NodeOrchestrationOut
    balance: DistributedLoadBalanceOut
    evolution: NetworkEvolutionOut
    cluster_id: str
    rebalance_applied: bool
    cooldown_applied: bool
    explanation: str
