"""
Pydantic response schemas for Phase 15 — Production Infrastructure & Enterprise Platform Layer.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Task Orchestrator schemas ─────────────────────────────────────────────────

class WorkerStateOut(BaseModel):
    worker_id:      str
    specialization: str
    capacity:       float
    current_load:   float
    active_tasks:   int
    status:         str
    assigned_tasks: List[str]


class TaskAssignmentOut(BaseModel):
    task_id:         str
    task_type:       str
    assigned_worker: str
    fallback_worker: Optional[str]
    queue_position:  int
    status:          str
    rationale:       str
    affinity_match:  bool


class TaskOrchestrationOut(BaseModel):
    plan_id:             str
    cluster_id:          str
    workers:             List[WorkerStateOut]
    assignments:         List[TaskAssignmentOut]
    queued_count:        int
    assigned_count:      int
    rejected_count:      int
    retry_queue_count:   int
    queue_depth:         int
    worker_utilization:  float
    overloaded_workers:  List[str]
    idle_workers:        List[str]
    explanation:         str


# ── Event Stream schemas ──────────────────────────────────────────────────────

class InfraEventOut(BaseModel):
    event_id:   str
    event_type: str
    source:     str
    severity:   str
    payload:    Dict[str, Any]
    sequence:   int
    ts:         float


class EventStreamStatsOut(BaseModel):
    buffer_depth:         int
    buffer_capacity:      int
    total_published:      int
    total_dropped:        int
    subscriber_count:     int
    event_type_counts:    Dict[str, int]
    backpressure_active:  bool
    recent_events:        List[InfraEventOut]


# ── Observability schemas ─────────────────────────────────────────────────────

class MetricSampleOut(BaseModel):
    metric_id:   str
    name:        str
    value:       float
    unit:        str
    layer:       str
    status:      str
    threshold:   float
    explanation: str


class AnomalyAlertOut(BaseModel):
    alert_id:    str
    metric_name: str
    severity:    str
    current:     float
    threshold:   float
    message:     str
    action:      str


class ObservabilityReportOut(BaseModel):
    report_id:       str
    cluster_id:      str
    metrics:         List[MetricSampleOut]
    anomalies:       List[AnomalyAlertOut]
    overall_health:  float
    health_grade:    str
    alert_level:     str
    p95_latency_ms:  float
    error_rate:      float
    cache_hit_rate:  float
    queue_depth:     int
    active_workers:  int
    worker_util:     float
    explanation:     str


# ── Tenant Isolation schemas ──────────────────────────────────────────────────

class TenantAllocationOut(BaseModel):
    allocation_id:       str
    tenant_id:           str
    cluster_id:          str
    tier:                str
    quota_limits:        Dict[str, float]
    allocated_resources: Dict[str, float]
    quota_saturation:    Dict[str, float]
    enforcement_action:  str
    violation_flags:     List[str]
    isolation_active:    bool
    rate_limit_headers:  Dict[str, str]
    explanation:         str


# ── Cache Layer schemas ───────────────────────────────────────────────────────

class CacheStatsOut(BaseModel):
    total_entries:         int
    hit_count:             int
    miss_count:            int
    hit_rate:              float
    expired_evicted:       int
    lru_evicted:           int
    memory_bytes_estimate: int
    backend:               str
    backpressure_active:   bool


# ── Resilience Engine schemas ─────────────────────────────────────────────────

class CircuitBreakerOut(BaseModel):
    subsystem:     str
    state:         str
    error_rate:    float
    p95_latency:   float
    failure_count: int
    trip_reason:   str
    recovery_hint: str


class ResilienceActionOut(BaseModel):
    action_id:      str
    action_type:    str
    subsystem:      str
    trigger_reason: str
    recovery_plan:  str
    cascade_risk:   str
    applied:        bool
    rollback_info:  str


class ResilienceReportOut(BaseModel):
    report_id:             str
    cluster_id:            str
    circuit_breakers:      List[CircuitBreakerOut]
    actions:               List[ResilienceActionOut]
    protected_subsystems:  List[str]
    degraded_subsystems:   List[str]
    failed_subsystems:     List[str]
    open_circuits:         List[str]
    half_open_circuits:    List[str]
    overall_resilience:    float
    cascade_risk:          str
    infrastructure_stable: bool
    explanation:           str


# ── Deployment Orchestrator schemas ──────────────────────────────────────────

class ServiceDeploymentOut(BaseModel):
    service_name:     str
    current_version:  str
    target_version:   str
    replicas:         int
    status:           str
    rollout_stage:    str
    traffic_pct:      float
    health_check:     bool
    rollback_version: str
    rollback_steps:   List[str]
    deploy_reason:    str


class DeploymentPlanOut(BaseModel):
    plan_id:             str
    cluster_id:          str
    rollout_strategy:    str
    service_deployments: List[ServiceDeploymentOut]
    healthy_services:    List[str]
    deploying_services:  List[str]
    degraded_services:   List[str]
    failed_services:     List[str]
    overall_health:      str
    readiness_score:     float
    rollback_available:  bool
    blocked_reason:      Optional[str]
    explanation:         str


# ── Live Infrastructure State schemas ────────────────────────────────────────

class LiveInfrastructureOut(BaseModel):
    snapshot_id:           str
    cluster_id:            Optional[str]
    active_workers:        int
    worker_utilization:    float
    overloaded_workers:    List[str]
    queue_depth:           int
    tasks_assigned:        int
    tasks_queued:          int
    tasks_rejected:        int
    health_grade:          str
    overall_health:        float
    alert_level:           str
    p95_latency_ms:        float
    error_rate:            float
    anomaly_count:         int
    cache_hit_rate:        float
    cache_entries:         int
    cache_backend:         str
    cache_backpressure:    bool
    overall_resilience:    float
    open_circuits:         List[str]
    half_open_circuits:    List[str]
    cascade_risk:          str
    infrastructure_stable: bool
    active_tenants:        int
    throttled_tenants:     int
    isolated_tenants:      int
    deployment_health:     str
    healthy_services:      List[str]
    deploying_services:    List[str]
    failed_services:       List[str]
    readiness_score:       float
    event_buffer_depth:    int
    events_published:      int
    backpressure_active:   bool
    overall_confidence:    float
    explanation:           str
    updated_at:            str
    is_stale:              bool
    source_layers:         List[str]


# ── Composite / request schemas ───────────────────────────────────────────────

class InfraRebalanceRequest(BaseModel):
    cluster_id:  str = "default_cluster"
    tenant_id:   str = "default"
    force:       bool = False
    context:     Optional[Dict[str, Any]] = None


class InfraRebalanceOut(BaseModel):
    tasks:       TaskOrchestrationOut
    resilience:  ResilienceReportOut
    deployment:  DeploymentPlanOut
    cluster_id:  str
    rebalance_applied: bool
    cooldown_applied:  bool
    explanation: str
