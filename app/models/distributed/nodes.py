"""
DB models for Phase 14 — Distributed Cognitive Network Layer.

Tables:
  cognitive_nodes              — registered cognitive node registry
  distributed_sessions         — cluster coordination session records
  federated_consensus_records  — federated directive aggregation records
  shared_memory_snapshots      — memory synchronization event records
  distributed_workloads        — workload distribution and migration records
  network_evolution_cycles     — network topology evolution records
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class CognitiveNode(Base):
    __tablename__ = "cognitive_nodes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    node_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True, unique=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    specialization: Mapped[str] = mapped_column(String(32), nullable=False)
    region: Mapped[str] = mapped_column(String(32), nullable=False)
    capacity: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    current_load: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    health_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    is_overloaded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    assigned_workloads: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    __table_args__ = (
        Index("ix_cognitive_nodes_cluster_status", "cluster_id", "status"),
    )


class DistributedSession(Base):
    __tablename__ = "distributed_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    active_nodes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    degraded_nodes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    isolated_nodes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    cluster_utilization: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    topology_healthy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    federated_directive: Mapped[str] = mapped_column(String(32), nullable=False, default="maintain")
    federation_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    mesh_coherence: Mapped[float] = mapped_column(Float, nullable=False, default=0.75)
    sync_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_distributed_sessions_cluster_created", "cluster_id", "created_at"),
    )


class FederatedConsensusRecord(Base):
    __tablename__ = "federated_consensus_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    consensus_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    federated_directive: Mapped[str] = mapped_column(String(32), nullable=False, default="maintain")
    federated_urgency: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    conflict_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dominant_node: Mapped[str | None] = mapped_column(String(32), nullable=True)
    contributing_nodes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    excluded_nodes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    uncertainty_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    node_inputs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    conflicts: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_federated_consensus_cluster_created", "cluster_id", "created_at"),
    )


class SharedMemorySnapshot(Base):
    __tablename__ = "shared_memory_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    sync_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    sync_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    memories_replicated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    memories_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflicts_detected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflicts_resolved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    nodes_synced: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    nodes_needing_resync: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    consistency_level: Mapped[str] = mapped_column(String(16), nullable=False, default="eventual")
    operations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_shared_memory_cluster_created", "cluster_id", "created_at"),
    )


class DistributedWorkload(Base):
    __tablename__ = "distributed_workloads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    balance_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    cluster_utilization: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    overloaded_nodes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    receiver_nodes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    node_allocations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    migrations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    balance_achieved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_distributed_workloads_cluster_created", "cluster_id", "created_at"),
    )


class NetworkEvolutionCycle(Base):
    __tablename__ = "network_evolution_cycles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evolution_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    current_topology: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    proposed_topology: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    mutations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    total_efficiency_gain: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    applied_mutations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    suppressed_mutations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    topology_stable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_network_evolution_cluster_created", "cluster_id", "created_at"),
    )
