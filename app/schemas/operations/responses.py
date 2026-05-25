"""
Pydantic response schemas for Phase 11 — Operational AI Infrastructure Layer.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Workflow schemas ───────────────────────────────────────────────────────────

class StageSpecOut(BaseModel):
    stage: str
    dependencies: List[str]
    estimated_seconds: int
    priority: int
    can_run_parallel: bool
    retry_limit: int
    rationale: str


class WorkflowPlanOut(BaseModel):
    workflow_id: str
    channel_id: str
    platform: str
    stages: List[StageSpecOut]
    execution_order: List[List[str]]
    total_estimated_seconds: int
    stage_count: int
    has_conflicts: bool
    conflict_details: List[str]
    cooldown_violations: List[str]
    explanation: str
    generated_at: datetime


# ── Queue schemas ──────────────────────────────────────────────────────────────

class QueueTaskOut(BaseModel):
    task_id: str
    channel_id: str
    task_type: str
    priority: str
    retry_count: int
    max_retries: int
    status: str
    error: Optional[str]
    execution_ms: Optional[int]
    created_at: float


class QueueSnapshotOut(BaseModel):
    pending_count: int
    running_count: int
    done_count: int
    failed_count: int
    total_capacity: int
    depth_pct: float
    is_overloaded: bool
    tasks: List[QueueTaskOut]
    explanation: str
    generated_at: datetime


# ── Pipeline schemas ───────────────────────────────────────────────────────────

class PipelineStageOut(BaseModel):
    stage_id: str
    name: str
    status: str
    attempt_count: int
    failure_count: int
    duration_ms: Optional[int]
    error: Optional[str]
    isolated: bool
    output_summary: Optional[str]


class PipelineOut(BaseModel):
    pipeline_id: str
    channel_id: str
    platform: str
    stages: List[PipelineStageOut]
    health_score: float
    health_label: str
    active_stage: Optional[str]
    completed_stages: int
    failed_stages: int
    isolated_stages: int
    is_resumable: bool
    explanation: str
    generated_at: datetime


# ── Alert schemas ──────────────────────────────────────────────────────────────

class OperationalAlertOut(BaseModel):
    alert_id: str
    severity: str
    category: str
    message: str
    metric_name: str
    value: float
    threshold: float
    recommended_action: str
    resolved: bool = False


# ── Health / observability schemas ─────────────────────────────────────────────

class HealthMetricsOut(BaseModel):
    avg_task_latency_ms: float
    p95_latency_ms: float
    task_throughput_rpm: float
    failure_rate: float
    retry_rate: float
    queue_depth_pct: float
    api_pressure: float
    total_tasks: int
    failed_tasks: int
    retried_tasks: int


class OperationalHealthOut(BaseModel):
    health_score: float
    health_label: str
    alerts: List[OperationalAlertOut]
    metrics: HealthMetricsOut
    drift_detected: bool
    drift_details: List[str]
    bottlenecks: List[str]
    explanation: str
    generated_at: datetime


# ── Resource schemas ───────────────────────────────────────────────────────────

class ProviderBucketOut(BaseModel):
    provider: str
    limit_per_minute: int
    allocated: int
    reserved: int
    available: int
    utilization: float
    is_overloaded: bool


class ChannelAllocationOut(BaseModel):
    channel_id: str
    platform: str
    requests_granted: int
    requests_limit: int
    provider_buckets: List[str]
    priority_level: str
    throttle_active: bool
    rationale: str


class ResourceSnapshotOut(BaseModel):
    provider_buckets: List[ProviderBucketOut]
    channel_allocations: List[ChannelAllocationOut]
    total_channels: int
    overloaded_providers: List[str]
    global_utilization: float
    is_globally_overloaded: bool
    explanation: str
    generated_at: datetime


# ── Recovery schemas ───────────────────────────────────────────────────────────

class RecoveryRecordOut(BaseModel):
    recovery_id: str
    task_id: str
    task_type: str
    channel_id: str
    action: str
    attempt_number: int
    backoff_seconds: float
    rationale: str
    created_at: str


class RecoveryPlanOut(BaseModel):
    plan_id: str
    channel_id: str
    total_failed: int
    recoverable: List[RecoveryRecordOut]
    isolated: List[RecoveryRecordOut]
    skipped: List[RecoveryRecordOut]
    escalated: List[RecoveryRecordOut]
    cascade_detected: bool
    cascade_details: str
    abort_recovery: bool
    estimated_recovery_seconds: float
    explanation: str
    generated_at: datetime


# ── Campaign execution schemas ─────────────────────────────────────────────────

class UploadSlotOut(BaseModel):
    slot_index: int
    campaign_id: str
    video_sequence: int
    platform: str
    scheduled_at: str
    hook_style: str
    cta_type: str
    theme: str
    duration_target_seconds: int
    approved: bool
    executed: bool
    notes: str


class CampaignExecutionOut(BaseModel):
    campaign_id: str
    channel_id: str
    platform: str
    state: str
    upload_slots: List[UploadSlotOut]
    total_uploads: int
    completed_uploads: int
    pending_uploads: int
    approval_required: bool
    rollout_start: Optional[str]
    rollout_end: Optional[str]
    daily_limit: int
    gap_hours: float
    explanation: str
    generated_at: datetime


# ── Operational metrics summary ────────────────────────────────────────────────

class OperationalMetricsOut(BaseModel):
    total_workflow_runs: int
    total_tasks: int
    tasks_pending: int
    tasks_running: int
    tasks_done: int
    tasks_failed: int
    active_pipelines: int
    unresolved_alerts: int
    critical_alerts: int
    warning_alerts: int
    queue_depth_pct: float
    overall_health_score: float
    overall_health_label: str
    generated_at: datetime


# ── Operational Consensus (Part 9) ────────────────────────────────────────────

class OperationalConsensusOut(BaseModel):
    channel_id: str
    platform: str

    # Execution state
    workflow_stage_count: int
    execution_order: List[List[str]]
    active_phase: Optional[str]

    # Queue state
    queue_depth_pct: float
    is_queue_overloaded: bool

    # Health
    health_score: float
    health_label: str
    critical_alerts: int
    warning_alerts: int

    # Resource
    global_resource_utilization: float
    is_resource_overloaded: bool

    # Recovery
    failed_tasks_recoverable: int
    cascade_risk: bool

    # Prioritization
    execution_urgency: str       # low | medium | high | critical
    top_bottleneck: Optional[str]
    recommended_action: str

    generated_at: datetime


# ── Request schemas ────────────────────────────────────────────────────────────

class ExecuteWorkflowRequest(BaseModel):
    stages: Optional[List[str]] = None
    context: Optional[Dict[str, Any]] = None


class RunRecoveryRequest(BaseModel):
    failed_task_ids: Optional[List[str]] = None  # None = recover all failed tasks
