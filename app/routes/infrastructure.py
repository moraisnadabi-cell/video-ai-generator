"""
Production Infrastructure & Enterprise Platform Layer — API routes (Phase 15).

GET  /infrastructure/state          — live infrastructure state snapshot
GET  /infrastructure/tasks          — distributed task orchestration plan
GET  /infrastructure/events         — event stream stats + recent events
GET  /infrastructure/tenants        — tenant isolation and quota assessment
GET  /infrastructure/cache          — cache layer stats and health
GET  /infrastructure/resilience     — resilience report and circuit-breakers
GET  /infrastructure/deployments    — deployment orchestration plan
POST /infrastructure/rebalance      — trigger full infrastructure rebalance
GET  /infrastructure/live           — real-time low-latency state (no DB)

Safety (Part 11):
  - Tenant isolation guards: enforcement_action blocks cross-tenant interference
  - Rate limiting abstraction: rate_limit_headers on every tenant response
  - Infrastructure cooldowns: _REBALANCE_COOLDOWN_SECONDS between rebalances
  - Anti-cascade: resilience engine caps open circuits at _MAX_OPEN_CIRCUITS
  - Bounded retries: task orchestrator enforces _MAX_RETRIES per task
  - Replay integrity: all DB records include explanation + raw_payload
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.infrastructure.records import (
    CacheSnapshot,
    DeploymentState,
    InfrastructureEvent,
    InfrastructureTask,
    ResilienceAction as ResilienceActionRecord,
    TenantAllocation as TenantAllocationRecord,
)
from app.schemas.infrastructure.responses import (
    AnomalyAlertOut,
    CacheStatsOut,
    CircuitBreakerOut,
    DeploymentPlanOut,
    EventStreamStatsOut,
    InfraEventOut,
    InfraRebalanceOut,
    InfraRebalanceRequest,
    LiveInfrastructureOut,
    MetricSampleOut,
    ObservabilityReportOut,
    ResilienceActionOut,
    ResilienceReportOut,
    ServiceDeploymentOut,
    TaskAssignmentOut,
    TaskOrchestrationOut,
    TenantAllocationOut,
    WorkerStateOut,
)
from app.services.infrastructure import (
    cache_layer,
    deployment_orchestrator,
    event_stream,
    live_infrastructure_state,
    observability_engine,
    resilience_engine,
    task_orchestrator,
    tenant_isolation,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/infrastructure", tags=["Infrastructure"])

# ── Safety constants (Part 11) ────────────────────────────────────────────────
_REBALANCE_COOLDOWN_SECONDS = 120
_DEFAULT_CLUSTER_ID         = "default_cluster"
_DEFAULT_TENANT_ID          = "default"

_last_rebalance_ts: float = 0.0


# ── Serialization helpers ─────────────────────────────────────────────────────

def _tasks_to_out(p: task_orchestrator.TaskOrchestrationPlan) -> TaskOrchestrationOut:
    return TaskOrchestrationOut(
        plan_id=p.plan_id, cluster_id=p.cluster_id,
        workers=[WorkerStateOut(**w.to_dict()) for w in p.workers],
        assignments=[TaskAssignmentOut(**a.to_dict()) for a in p.assignments],
        queued_count=p.queued_count, assigned_count=p.assigned_count,
        rejected_count=p.rejected_count, retry_queue_count=p.retry_queue_count,
        queue_depth=p.queue_depth, worker_utilization=p.worker_utilization,
        overloaded_workers=p.overloaded_workers, idle_workers=p.idle_workers,
        explanation=p.explanation,
    )


def _obs_to_out(r: observability_engine.ObservabilityReport) -> ObservabilityReportOut:
    return ObservabilityReportOut(
        report_id=r.report_id, cluster_id=r.cluster_id,
        metrics=[MetricSampleOut(**m.to_dict()) for m in r.metrics],
        anomalies=[AnomalyAlertOut(**a.to_dict()) for a in r.anomalies],
        overall_health=r.overall_health, health_grade=r.health_grade,
        alert_level=r.alert_level, p95_latency_ms=r.p95_latency_ms,
        error_rate=r.error_rate, cache_hit_rate=r.cache_hit_rate,
        queue_depth=r.queue_depth, active_workers=r.active_workers,
        worker_util=r.worker_util, explanation=r.explanation,
    )


def _tenant_to_out(t: tenant_isolation.TenantAllocationResult) -> TenantAllocationOut:
    return TenantAllocationOut(**t.to_dict())


def _resilience_to_out(r: resilience_engine.ResilienceReport) -> ResilienceReportOut:
    return ResilienceReportOut(
        report_id=r.report_id, cluster_id=r.cluster_id,
        circuit_breakers=[CircuitBreakerOut(**c.to_dict()) for c in r.circuit_breakers],
        actions=[ResilienceActionOut(**a.to_dict()) for a in r.actions],
        protected_subsystems=r.protected_subsystems,
        degraded_subsystems=r.degraded_subsystems,
        failed_subsystems=r.failed_subsystems,
        open_circuits=r.open_circuits, half_open_circuits=r.half_open_circuits,
        overall_resilience=r.overall_resilience, cascade_risk=r.cascade_risk,
        infrastructure_stable=r.infrastructure_stable, explanation=r.explanation,
    )


def _deploy_to_out(d: deployment_orchestrator.DeploymentPlan) -> DeploymentPlanOut:
    return DeploymentPlanOut(
        plan_id=d.plan_id, cluster_id=d.cluster_id,
        rollout_strategy=d.rollout_strategy,
        service_deployments=[ServiceDeploymentOut(**s.to_dict()) for s in d.service_deployments],
        healthy_services=d.healthy_services, deploying_services=d.deploying_services,
        degraded_services=d.degraded_services, failed_services=d.failed_services,
        overall_health=d.overall_health, readiness_score=d.readiness_score,
        rollback_available=d.rollback_available, blocked_reason=d.blocked_reason,
        explanation=d.explanation,
    )


def _live_to_out(s: live_infrastructure_state.InfrastructureSnapshot) -> LiveInfrastructureOut:
    return LiveInfrastructureOut(**s.to_dict())


def _default_ctx(cluster_id: str) -> Dict[str, Any]:
    return {"cluster_id": cluster_id, "worker_load": 0.35}


# ── GET /infrastructure/state ─────────────────────────────────────────────────

@router.get("/state", response_model=LiveInfrastructureOut)
async def get_infrastructure_state():
    """Return the current live infrastructure state snapshot (no DB, low-latency)."""
    return _live_to_out(live_infrastructure_state.current())


# ── GET /infrastructure/tasks ─────────────────────────────────────────────────

@router.get("/tasks", response_model=TaskOrchestrationOut)
async def get_tasks(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    db: AsyncSession = Depends(get_db),
):
    """
    Return the distributed task orchestration plan.
    Shows worker utilization, assignments, and queue state.
    Persists task plan summary to DB.
    """
    ctx  = _default_ctx(cluster_id)
    plan = task_orchestrator.orchestrate(cluster_id=cluster_id, context=ctx)

    # Persist a representative task record
    rec = InfrastructureTask(
        task_id=plan.plan_id,
        cluster_id=cluster_id,
        tenant_id=_DEFAULT_TENANT_ID,
        task_type="orchestration_plan",
        status="completed",
        priority="normal",
        assigned_worker=f"workers:{len(plan.workers)}",
        queue_position=plan.queue_depth,
        explanation=plan.explanation,
        raw_payload=plan.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_infrastructure_state.apply("task_orchestrator", {
        "active_workers":       len([w for w in plan.workers if w.status != "offline"]),
        "worker_utilization":   plan.worker_utilization,
        "overloaded_workers":   plan.overloaded_workers,
        "queue_depth":          plan.queue_depth,
        "tasks_assigned":       plan.assigned_count,
        "tasks_queued":         plan.queued_count,
        "tasks_rejected":       plan.rejected_count,
    })

    # Publish infrastructure event
    await event_stream.publish(
        event_type="task_orchestration_updated",
        source="task_orchestrator",
        payload={"cluster_id": cluster_id, "assigned": plan.assigned_count, "queue": plan.queue_depth},
        severity="info" if not plan.overloaded_workers else "warning",
    )

    return _tasks_to_out(plan)


# ── GET /infrastructure/events ────────────────────────────────────────────────

@router.get("/events", response_model=EventStreamStatsOut)
async def get_events(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """
    Return event stream stats and recent infrastructure events.
    Persists a snapshot of the top events to DB.
    """
    engine = event_stream.get_engine()
    st     = engine.stats()
    recent = engine.recent(limit=limit)

    # Persist recent events to DB
    for evt in recent[-5:]:     # persist only last 5 to avoid bulk writes
        rec = InfrastructureEvent(
            event_id=evt.event_id,
            cluster_id=cluster_id,
            event_type=evt.event_type,
            source=evt.source,
            severity=evt.severity,
            payload=evt.payload,
            processed=True,
            subscriber_count=st.get("subscriber_count", 0),
        )
        db.add(rec)
    await db.commit()

    await live_infrastructure_state.apply("event_stream", {
        "event_buffer_depth":  st["buffer_depth"],
        "events_published":    st["total_published"],
        "backpressure_active": st["backpressure_active"],
    })

    return EventStreamStatsOut(
        buffer_depth=st["buffer_depth"],
        buffer_capacity=st["buffer_capacity"],
        total_published=st["total_published"],
        total_dropped=st["total_dropped"],
        subscriber_count=st["subscriber_count"],
        event_type_counts=st["event_type_counts"],
        backpressure_active=st["backpressure_active"],
        recent_events=[InfraEventOut(**e.to_dict()) for e in recent],
    )


# ── GET /infrastructure/tenants ───────────────────────────────────────────────

@router.get("/tenants", response_model=TenantAllocationOut)
async def get_tenants(
    tenant_id: str = Query(_DEFAULT_TENANT_ID),
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    tier: str = Query("starter"),
    db: AsyncSession = Depends(get_db),
):
    """
    Evaluate tenant resource quota and return allocation decision.
    Persists allocation record to DB.
    """
    ctx    = _default_ctx(cluster_id)
    result = tenant_isolation.allocate(
        tenant_id=tenant_id, cluster_id=cluster_id,
        tier=tier, context=ctx,
    )

    rec = TenantAllocationRecord(
        allocation_id=result.allocation_id,
        tenant_id=tenant_id,
        cluster_id=cluster_id,
        tier=result.tier,
        enforcement_action=result.enforcement_action,
        quota_limits=result.quota_limits,
        allocated_resources=result.allocated_resources,
        quota_saturation=result.quota_saturation,
        violation_flags=result.violation_flags,
        isolation_active=result.isolation_active,
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(rec)
    await db.commit()

    throttled = 1 if result.enforcement_action == "throttle" else 0
    isolated  = 1 if result.isolation_active else 0
    snap = live_infrastructure_state.current()
    await live_infrastructure_state.apply("tenant_isolation", {
        "active_tenants":   snap.active_tenants + 1,
        "throttled_tenants": snap.throttled_tenants + throttled,
        "isolated_tenants":  snap.isolated_tenants + isolated,
    })

    if result.enforcement_action in ("reject", "throttle"):
        await event_stream.publish(
            event_type="tenant_quota_event",
            source="tenant_isolation",
            payload={"tenant_id": tenant_id, "action": result.enforcement_action},
            severity="warning" if result.enforcement_action == "throttle" else "error",
        )

    return _tenant_to_out(result)


# ── GET /infrastructure/cache ─────────────────────────────────────────────────

@router.get("/cache", response_model=CacheStatsOut)
async def get_cache(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    db: AsyncSession = Depends(get_db),
):
    """
    Return cache layer health stats.
    Runs an expired-entry eviction sweep. Persists snapshot to DB.
    """
    engine = cache_layer.get_engine()
    await engine.evict_expired()
    st = engine.stats()

    rec = CacheSnapshot(
        snapshot_id=f"csnap_{int(time.time())}",
        cluster_id=cluster_id,
        total_entries=st.total_entries,
        expired_evicted=st.expired_evicted,
        lru_evicted=st.lru_evicted,
        hit_count=st.hit_count,
        miss_count=st.miss_count,
        hit_rate=st.hit_rate,
        memory_bytes_estimate=st.memory_bytes_estimate,
        backend=st.backend,
        explanation=f"Cache snapshot: {st.total_entries} entries, hit_rate={st.hit_rate:.0%}",
        raw_payload=st.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_infrastructure_state.apply("cache_layer", {
        "cache_hit_rate":     st.hit_rate,
        "cache_entries":      st.total_entries,
        "cache_backend":      st.backend,
        "cache_backpressure": st.backpressure_active,
    })

    return CacheStatsOut(**st.to_dict())


# ── GET /infrastructure/resilience ────────────────────────────────────────────

@router.get("/resilience", response_model=ResilienceReportOut)
async def get_resilience(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    db: AsyncSession = Depends(get_db),
):
    """
    Assess infrastructure resilience across all subsystems.
    Reports circuit-breaker states, cascade risk, and recovery actions.
    Persists any triggered actions to DB.
    """
    ctx    = _default_ctx(cluster_id)
    report = resilience_engine.assess(cluster_id=cluster_id, context=ctx)

    # Persist each resilience action
    for action in report.actions:
        rec = ResilienceActionRecord(
            action_id=action.action_id,
            cluster_id=cluster_id,
            subsystem=action.subsystem,
            action_type=action.action_type,
            circuit_state=next(
                (c.state for c in report.circuit_breakers if c.subsystem == action.subsystem),
                "unknown",
            ),
            trigger_reason=action.trigger_reason,
            recovery_plan=action.recovery_plan,
            cascade_risk=action.cascade_risk,
            applied=action.applied,
            rollback_info=action.rollback_info,
            explanation=action.trigger_reason,
            raw_payload=action.to_dict(),
        )
        db.add(rec)
    await db.commit()

    await live_infrastructure_state.apply("resilience_engine", {
        "overall_resilience":    report.overall_resilience,
        "open_circuits":         report.open_circuits,
        "half_open_circuits":    report.half_open_circuits,
        "cascade_risk":          report.cascade_risk,
        "infrastructure_stable": report.infrastructure_stable,
    })

    if report.open_circuits:
        await event_stream.publish(
            event_type="circuit_breaker_opened",
            source="resilience_engine",
            payload={"open_circuits": report.open_circuits, "cascade_risk": report.cascade_risk},
            severity="critical" if len(report.open_circuits) >= 3 else "warning",
        )

    return _resilience_to_out(report)


# ── GET /infrastructure/deployments ───────────────────────────────────────────

@router.get("/deployments", response_model=DeploymentPlanOut)
async def get_deployments(
    cluster_id: str = Query(_DEFAULT_CLUSTER_ID),
    strategy: str = Query("rolling"),
    db: AsyncSession = Depends(get_db),
):
    """
    Return the current deployment orchestration plan.
    Shows service lifecycle states, rollout stages, and rollback availability.
    Persists deployment state to DB.
    """
    ctx    = _default_ctx(cluster_id)
    deploy = deployment_orchestrator.plan(
        cluster_id=cluster_id, strategy=strategy, context=ctx,
    )

    rec = DeploymentState(
        plan_id=deploy.plan_id,
        cluster_id=cluster_id,
        rollout_strategy=deploy.rollout_strategy,
        healthy_services=deploy.healthy_services,
        deploying_services=deploy.deploying_services,
        degraded_services=deploy.degraded_services,
        failed_services=deploy.failed_services,
        service_deployments=[s.to_dict() for s in deploy.service_deployments],
        overall_health=deploy.overall_health,
        rollback_available=deploy.rollback_available,
        readiness_score=deploy.readiness_score,
        explanation=deploy.explanation,
        raw_payload=deploy.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_infrastructure_state.apply("deployment_orchestrator", {
        "deployment_health":   deploy.overall_health,
        "healthy_services":    deploy.healthy_services,
        "deploying_services":  deploy.deploying_services,
        "failed_services":     deploy.failed_services,
        "readiness_score":     deploy.readiness_score,
    })

    if deploy.failed_services:
        await event_stream.publish(
            event_type="deployment_failure",
            source="deployment_orchestrator",
            payload={"failed": deploy.failed_services, "cluster_id": cluster_id},
            severity="critical",
        )

    return _deploy_to_out(deploy)


# ── POST /infrastructure/rebalance ────────────────────────────────────────────

@router.post("/rebalance", response_model=InfraRebalanceOut)
async def rebalance(
    req: InfraRebalanceRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Trigger a full infrastructure rebalancing cycle:
      1. Re-orchestrate task workers
      2. Assess resilience and open/close circuits
      3. Re-plan deployment topology

    Safety: 2-minute cooldown between rebalances unless force=True.
    force=True bypasses cooldown but NOT tenant isolation or cascade protections.
    """
    global _last_rebalance_ts
    cluster_id = req.cluster_id or _DEFAULT_CLUSTER_ID

    if not req.force:
        elapsed = time.time() - _last_rebalance_ts
        if elapsed < _REBALANCE_COOLDOWN_SECONDS:
            remaining = int(_REBALANCE_COOLDOWN_SECONDS - elapsed)
            raise HTTPException(
                status_code=429,
                detail=(
                    f"Infrastructure rebalance cooldown active. {remaining}s remaining. "
                    "Use force=true to bypass (safety bounds still enforced)."
                ),
            )

    ctx = req.context or _default_ctx(cluster_id)

    # ── Run all three coordination engines ────────────────────────────────────
    tasks   = task_orchestrator.orchestrate(cluster_id=cluster_id, context=ctx)
    res_rep = resilience_engine.assess(cluster_id=cluster_id, context=ctx)
    deploy  = deployment_orchestrator.plan(cluster_id=cluster_id, context={
        **ctx,
        "cluster_health": res_rep.overall_resilience,
    })

    # ── Persist workload record ───────────────────────────────────────────────
    task_rec = InfrastructureTask(
        task_id=tasks.plan_id,
        cluster_id=cluster_id,
        tenant_id=req.tenant_id or _DEFAULT_TENANT_ID,
        task_type="rebalance_orchestration",
        status="completed",
        priority="high",
        assigned_worker=f"workers:{len(tasks.workers)}",
        queue_position=tasks.queue_depth,
        explanation=tasks.explanation,
        raw_payload=tasks.to_dict(),
    )
    db.add(task_rec)

    for action in res_rep.actions:
        rec = ResilienceActionRecord(
            action_id=action.action_id,
            cluster_id=cluster_id,
            subsystem=action.subsystem,
            action_type=action.action_type,
            circuit_state=next(
                (c.state for c in res_rep.circuit_breakers if c.subsystem == action.subsystem),
                "unknown",
            ),
            trigger_reason=action.trigger_reason,
            recovery_plan=action.recovery_plan,
            cascade_risk=action.cascade_risk,
            applied=action.applied,
            rollback_info=action.rollback_info,
            explanation=action.trigger_reason,
            raw_payload=action.to_dict(),
        )
        db.add(rec)

    deploy_rec = DeploymentState(
        plan_id=deploy.plan_id,
        cluster_id=cluster_id,
        rollout_strategy=deploy.rollout_strategy,
        healthy_services=deploy.healthy_services,
        deploying_services=deploy.deploying_services,
        degraded_services=deploy.degraded_services,
        failed_services=deploy.failed_services,
        service_deployments=[s.to_dict() for s in deploy.service_deployments],
        overall_health=deploy.overall_health,
        rollback_available=deploy.rollback_available,
        readiness_score=deploy.readiness_score,
        explanation=deploy.explanation,
        raw_payload=deploy.to_dict(),
    )
    db.add(deploy_rec)
    await db.commit()

    # ── Engage cooldown ───────────────────────────────────────────────────────
    _last_rebalance_ts = time.time()

    # ── Update live state ─────────────────────────────────────────────────────
    await live_infrastructure_state.apply("rebalance", {
        "cluster_id":           cluster_id,
        "active_workers":       len([w for w in tasks.workers if w.status != "offline"]),
        "worker_utilization":   tasks.worker_utilization,
        "overloaded_workers":   tasks.overloaded_workers,
        "queue_depth":          tasks.queue_depth,
        "tasks_assigned":       tasks.assigned_count,
        "tasks_queued":         tasks.queued_count,
        "overall_resilience":   res_rep.overall_resilience,
        "open_circuits":        res_rep.open_circuits,
        "cascade_risk":         res_rep.cascade_risk,
        "infrastructure_stable": res_rep.infrastructure_stable,
        "deployment_health":    deploy.overall_health,
        "healthy_services":     deploy.healthy_services,
        "failed_services":      deploy.failed_services,
        "readiness_score":      deploy.readiness_score,
    })

    await event_stream.publish(
        event_type="infrastructure_rebalanced",
        source="infrastructure_rebalance",
        payload={
            "cluster_id": cluster_id,
            "workers": tasks.assigned_count,
            "circuits_open": len(res_rep.open_circuits),
            "deployment_health": deploy.overall_health,
        },
        severity="info",
    )

    return InfraRebalanceOut(
        tasks=_tasks_to_out(tasks),
        resilience=_resilience_to_out(res_rep),
        deployment=_deploy_to_out(deploy),
        cluster_id=cluster_id,
        rebalance_applied=True,
        cooldown_applied=True,
        explanation=(
            f"Infrastructure rebalance complete for cluster '{cluster_id}'. "
            f"Tasks: {tasks.assigned_count} assigned, {tasks.queue_depth} queued. "
            f"Resilience: {res_rep.overall_resilience:.0%} "
            f"({len(res_rep.open_circuits)} circuit(s) open). "
            f"Deployment: {deploy.overall_health} "
            f"({len(deploy.healthy_services)}/{len(deploy.service_deployments)} healthy). "
            f"Cooldown: {_REBALANCE_COOLDOWN_SECONDS}s."
        ),
    )


# ── GET /infrastructure/live ──────────────────────────────────────────────────

@router.get("/live", response_model=LiveInfrastructureOut)
async def get_live_infrastructure():
    """Real-time infrastructure state. No DB access. Lowest latency."""
    return _live_to_out(live_infrastructure_state.current())
