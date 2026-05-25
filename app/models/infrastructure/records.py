"""
DB models for Phase 15 — Production Infrastructure & Enterprise Platform Layer.

Tables:
  infrastructure_tasks      — distributed task execution records
  infrastructure_events     — infrastructure event stream records
  tenant_allocations        — tenant quota allocation records
  cache_snapshots           — cache layer state snapshots
  resilience_actions        — circuit-breaker and resilience actions
  deployment_states         — service deployment state records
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


class InfrastructureTask(Base):
    __tablename__ = "infrastructure_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    task_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    assigned_worker: Mapped[str | None] = mapped_column(String(32), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    queue_position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    execution_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_infra_tasks_cluster_tenant", "cluster_id", "tenant_id"),
        Index("ix_infra_tasks_status", "status"),
    )


class InfrastructureEvent(Base):
    __tablename__ = "infrastructure_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    event_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    processed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    subscriber_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_infra_events_cluster_type", "cluster_id", "event_type"),
        Index("ix_infra_events_created", "created_at"),
    )


class TenantAllocation(Base):
    __tablename__ = "tenant_allocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    allocation_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    tier: Mapped[str] = mapped_column(String(16), nullable=False, default="starter")
    enforcement_action: Mapped[str] = mapped_column(String(16), nullable=False, default="allow")
    quota_limits: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    allocated_resources: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    quota_saturation: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    violation_flags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    isolation_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_tenant_alloc_tenant_cluster", "tenant_id", "cluster_id"),
    )


class CacheSnapshot(Base):
    __tablename__ = "cache_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    snapshot_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    total_entries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expired_evicted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lru_evicted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    miss_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hit_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    memory_bytes_estimate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    backend: Mapped[str] = mapped_column(String(16), nullable=False, default="memory")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_cache_snapshots_cluster_created", "cluster_id", "created_at"),
    )


class ResilienceAction(Base):
    __tablename__ = "resilience_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    action_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    subsystem: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    action_type: Mapped[str] = mapped_column(String(32), nullable=False)
    circuit_state: Mapped[str] = mapped_column(String(16), nullable=False, default="closed")
    trigger_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recovery_plan: Mapped[str] = mapped_column(Text, nullable=False, default="")
    cascade_risk: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    applied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    rollback_info: Mapped[str] = mapped_column(Text, nullable=False, default="")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_resilience_actions_cluster_subsystem", "cluster_id", "subsystem"),
    )


class DeploymentState(Base):
    __tablename__ = "deployment_states"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    rollout_strategy: Mapped[str] = mapped_column(String(32), nullable=False, default="rolling")
    healthy_services: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    deploying_services: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    degraded_services: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    failed_services: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    service_deployments: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    overall_health: Mapped[str] = mapped_column(String(16), nullable=False, default="healthy")
    rollback_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    readiness_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_deployment_states_cluster_created", "cluster_id", "created_at"),
    )
