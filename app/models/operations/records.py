"""
DB models for Phase 11 — Operational AI Infrastructure Layer.

Tables:
  workflow_runs       — execution workflow instances and their stage plans
  execution_tasks     — individual task records with status and retry history
  pipeline_states     — multi-stage pipeline snapshots
  operational_alerts  — health alerts with severity and resolution state
  execution_queues    — queue depth snapshots for capacity monitoring
  recovery_logs       — failure recovery plans and audit trail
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


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workflow_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    stages: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    execution_order: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    total_estimated_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    has_conflicts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    conflict_details: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    cooldown_violations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_workflow_runs_channel_created", "channel_id", "created_at"),
    )


class ExecutionTask(Base):
    __tablename__ = "execution_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    workflow_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    execution_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_execution_tasks_channel_status", "channel_id", "status"),
        Index("ix_execution_tasks_created", "created_at"),
    )


class PipelineState(Base):
    __tablename__ = "pipeline_states"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    pipeline_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)

    stages: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    health_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    health_label: Mapped[str] = mapped_column(String(32), nullable=False, default="healthy")
    active_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    completed_stages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_stages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    isolated_stages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_resumable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_pipeline_states_channel_updated", "channel_id", "updated_at"),
    )


class OperationalAlert(Base):
    __tablename__ = "operational_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    alert_id: Mapped[str] = mapped_column(String(16), nullable=False)
    channel_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metric_name: Mapped[str] = mapped_column(String(64), nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_operational_alerts_severity_resolved", "severity", "resolved"),
        Index("ix_operational_alerts_created", "created_at"),
    )


class ExecutionQueueSnapshot(Base):
    __tablename__ = "execution_queues"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)

    pending_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    running_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    done_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    depth_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_overloaded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_execution_queues_created", "created_at"),
    )


class RecoveryLog(Base):
    __tablename__ = "recovery_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    total_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recoverable_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    isolated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    escalated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cascade_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    abort_recovery: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    estimated_recovery_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    records: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_recovery_logs_channel_created", "channel_id", "created_at"),
    )
