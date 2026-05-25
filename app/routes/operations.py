"""
Operational AI Infrastructure Layer — API routes (Phase 11).

GET  /operations/workflows
GET  /operations/queues
GET  /operations/pipelines
GET  /operations/alerts
GET  /operations/health
POST /operations/recovery/run
POST /operations/workflows/execute
GET  /operations/metrics
GET  /operations/channels/{channel_id}/consensus

Safety:
  - Cooldown enforcement on workflow execution
  - Cascade guard on recovery execution
  - Approval gates preserved on campaign execution
  - Queue overload → 429 with backpressure message
  - No auto-publishing; all execution is planning/coordination only
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.social.channel import SocialChannel
from app.models.operations.records import (
    ExecutionQueueSnapshot as QueueSnapshotRecord,
    ExecutionTask,
    OperationalAlert as AlertRecord,
    PipelineState,
    RecoveryLog,
    WorkflowRun,
)
from app.schemas.operations.responses import (
    ChannelAllocationOut,
    ExecuteWorkflowRequest,
    HealthMetricsOut,
    OperationalAlertOut,
    OperationalConsensusOut,
    OperationalHealthOut,
    OperationalMetricsOut,
    PipelineOut,
    PipelineStageOut,
    ProviderBucketOut,
    QueueSnapshotOut,
    QueueTaskOut,
    RecoveryPlanOut,
    RecoveryRecordOut,
    ResourceSnapshotOut,
    RunRecoveryRequest,
    StageSpecOut,
    WorkflowPlanOut,
)
from app.services.operations import (
    execution_queue,
    observability,
    recovery_engine,
    resource_coordinator,
    workflow_orchestrator,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/operations", tags=["Operations"])

# ── Safety constants ───────────────────────────────────────────────────────────
_WORKFLOW_COOLDOWN_SECONDS = 300    # 5 min between workflow executions per channel
_MAX_RECENT_TASKS          = 200    # limit for health computation


# ── Helpers ───────────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _channel_or_404(channel_id: str, db: AsyncSession) -> SocialChannel:
    r = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
    ch = r.scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    return ch


def _platform_str(channel: SocialChannel) -> str:
    p = channel.platform
    return p.value if hasattr(p, "value") else str(p)


async def _recent_tasks(db: AsyncSession, limit: int = _MAX_RECENT_TASKS) -> List[ExecutionTask]:
    r = await db.execute(
        select(ExecutionTask)
        .order_by(desc(ExecutionTask.created_at))
        .limit(limit)
    )
    return list(r.scalars().all())


def _task_dicts(tasks: List[ExecutionTask]) -> List[Dict[str, Any]]:
    return [
        {
            "task_id":      t.task_id,
            "task_type":    t.task_type,
            "status":       t.status,
            "retry_count":  t.retry_count,
            "execution_ms": t.execution_ms,
            "error":        t.error,
        }
        for t in tasks
    ]


# ── GET /workflows ─────────────────────────────────────────────────────────────

@router.get(
    "/workflows",
    response_model=List[WorkflowPlanOut],
    summary="List recent workflow run plans",
)
async def list_workflows(
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> List[WorkflowPlanOut]:
    r = await db.execute(
        select(WorkflowRun)
        .order_by(desc(WorkflowRun.created_at))
        .limit(limit)
    )
    runs = list(r.scalars().all())
    return [
        WorkflowPlanOut(
            workflow_id=run.workflow_id,
            channel_id=run.channel_id,
            platform=run.platform,
            stages=[
                StageSpecOut(**s) for s in (run.stages or [])
            ],
            execution_order=run.execution_order or [],
            total_estimated_seconds=run.total_estimated_seconds,
            stage_count=run.stage_count,
            has_conflicts=run.has_conflicts,
            conflict_details=run.conflict_details or [],
            cooldown_violations=run.cooldown_violations or [],
            explanation=run.explanation,
            generated_at=run.created_at,
        )
        for run in runs
    ]


# ── POST /workflows/execute ────────────────────────────────────────────────────

@router.post(
    "/workflows/execute",
    response_model=WorkflowPlanOut,
    summary="Plan and register a workflow execution (human triggers execution)",
)
async def execute_workflow(
    body: ExecuteWorkflowRequest,
    channel_id: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> WorkflowPlanOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)

    # Cooldown: check last workflow run for this channel
    cutoff = _now() - timedelta(seconds=_WORKFLOW_COOLDOWN_SECONDS)
    last_r = await db.execute(
        select(WorkflowRun)
        .where(
            WorkflowRun.channel_id == channel_id,
            WorkflowRun.created_at >= cutoff,
        )
        .order_by(desc(WorkflowRun.created_at))
        .limit(1)
    )
    last_run = last_r.scalar_one_or_none()
    if last_run:
        elapsed = (_now() - last_run.created_at.replace(tzinfo=timezone.utc)).total_seconds()
        remaining = int(_WORKFLOW_COOLDOWN_SECONDS - elapsed)
        raise HTTPException(
            status_code=429,
            detail=f"Workflow cooldown active: {remaining}s remaining. "
                   f"Prevents runaway execution.",
        )

    # Build last-run timestamps from DB for cooldown checks
    all_runs_r = await db.execute(
        select(WorkflowRun)
        .where(WorkflowRun.channel_id == channel_id)
        .order_by(desc(WorkflowRun.created_at))
        .limit(50)
    )
    all_runs = list(all_runs_r.scalars().all())
    last_stage_ts: Dict[str, float] = {}
    for run in all_runs:
        for stage in (run.stages or []):
            sval = stage.get("stage")
            if sval and sval not in last_stage_ts:
                last_stage_ts[sval] = run.created_at.timestamp()

    plan = workflow_orchestrator.plan(
        channel_id=channel_id,
        platform=platform,
        requested_stages=body.stages,
        last_run_timestamps=last_stage_ts,
        context=body.context,
    )

    record = WorkflowRun(
        workflow_id=plan.workflow_id,
        channel_id=channel_id,
        platform=platform,
        stages=[s.to_dict() for s in plan.stages],
        execution_order=plan.execution_order,
        total_estimated_seconds=plan.total_estimated_seconds,
        stage_count=plan.stage_count,
        has_conflicts=plan.has_conflicts,
        conflict_details=plan.conflict_details,
        cooldown_violations=plan.cooldown_violations,
        status="planned",
        explanation=plan.explanation,
        raw_payload=plan.to_dict(),
    )
    db.add(record)
    await db.commit()

    return WorkflowPlanOut(
        workflow_id=plan.workflow_id,
        channel_id=plan.channel_id,
        platform=plan.platform,
        stages=[StageSpecOut(**s.to_dict()) for s in plan.stages],
        execution_order=plan.execution_order,
        total_estimated_seconds=plan.total_estimated_seconds,
        stage_count=plan.stage_count,
        has_conflicts=plan.has_conflicts,
        conflict_details=plan.conflict_details,
        cooldown_violations=plan.cooldown_violations,
        explanation=plan.explanation,
        generated_at=_now(),
    )


# ── GET /queues ────────────────────────────────────────────────────────────────

@router.get(
    "/queues",
    response_model=QueueSnapshotOut,
    summary="Current execution queue state",
)
async def get_queue_snapshot(
    db: AsyncSession = Depends(get_db),
) -> QueueSnapshotOut:
    engine = execution_queue.get_engine()
    snap   = engine.snapshot()

    # Persist snapshot
    record = QueueSnapshotRecord(
        pending_count=snap.pending_count,
        running_count=snap.running_count,
        done_count=snap.done_count,
        failed_count=snap.failed_count,
        total_capacity=snap.total_capacity,
        depth_pct=snap.depth_pct,
        is_overloaded=snap.is_overloaded,
        explanation=snap.explanation,
    )
    db.add(record)
    await db.commit()

    return QueueSnapshotOut(
        pending_count=snap.pending_count,
        running_count=snap.running_count,
        done_count=snap.done_count,
        failed_count=snap.failed_count,
        total_capacity=snap.total_capacity,
        depth_pct=snap.depth_pct,
        is_overloaded=snap.is_overloaded,
        tasks=[QueueTaskOut(**t) for t in snap.tasks],
        explanation=snap.explanation,
        generated_at=_now(),
    )


# ── GET /pipelines ─────────────────────────────────────────────────────────────

@router.get(
    "/pipelines",
    response_model=List[PipelineOut],
    summary="Recent pipeline states",
)
async def list_pipelines(
    channel_id: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> List[PipelineOut]:
    q = select(PipelineState).order_by(desc(PipelineState.updated_at)).limit(limit)
    if channel_id:
        q = q.where(PipelineState.channel_id == channel_id)
    r = await db.execute(q)
    records = list(r.scalars().all())

    return [
        PipelineOut(
            pipeline_id=rec.pipeline_id,
            channel_id=rec.channel_id,
            platform=rec.platform,
            stages=[PipelineStageOut(**s) for s in (rec.stages or [])],
            health_score=rec.health_score,
            health_label=rec.health_label,
            active_stage=rec.active_stage,
            completed_stages=rec.completed_stages,
            failed_stages=rec.failed_stages,
            isolated_stages=rec.isolated_stages,
            is_resumable=rec.is_resumable,
            explanation=rec.explanation,
            generated_at=rec.updated_at,
        )
        for rec in records
    ]


# ── GET /alerts ────────────────────────────────────────────────────────────────

@router.get(
    "/alerts",
    response_model=List[OperationalAlertOut],
    summary="Active operational alerts",
)
async def list_alerts(
    resolved: bool = Query(False),
    severity: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> List[OperationalAlertOut]:
    q = (
        select(AlertRecord)
        .where(AlertRecord.resolved == resolved)
        .order_by(desc(AlertRecord.created_at))
        .limit(limit)
    )
    if severity:
        q = q.where(AlertRecord.severity == severity)
    r = await db.execute(q)
    records = list(r.scalars().all())

    return [
        OperationalAlertOut(
            alert_id=rec.alert_id,
            severity=rec.severity,
            category=rec.category,
            message=rec.message,
            metric_name=rec.metric_name,
            value=rec.metric_value,
            threshold=rec.threshold,
            recommended_action=rec.recommended_action,
            resolved=rec.resolved,
        )
        for rec in records
    ]


# ── GET /health ────────────────────────────────────────────────────────────────

@router.get(
    "/health",
    response_model=OperationalHealthOut,
    summary="Operational health assessment",
)
async def get_operational_health(
    db: AsyncSession = Depends(get_db),
) -> OperationalHealthOut:
    tasks = await _recent_tasks(db)
    task_dicts = _task_dicts(tasks)

    engine = execution_queue.get_engine()
    snap   = engine.snapshot()

    health = observability.assess(
        task_records=task_dicts,
        queue_snapshot=snap.to_dict(),
    )

    # Persist new alerts to DB
    for alert in health.alerts:
        rec = AlertRecord(
            alert_id=alert.alert_id,
            severity=alert.severity,
            category=alert.category,
            message=alert.message,
            metric_name=alert.metric_name,
            metric_value=alert.value,
            threshold=alert.threshold,
            recommended_action=alert.recommended_action,
            resolved=False,
        )
        db.add(rec)
    await db.commit()

    m = health.metrics
    return OperationalHealthOut(
        health_score=health.health_score,
        health_label=health.health_label,
        alerts=[
            OperationalAlertOut(
                alert_id=a.alert_id,
                severity=a.severity,
                category=a.category,
                message=a.message,
                metric_name=a.metric_name,
                value=a.value,
                threshold=a.threshold,
                recommended_action=a.recommended_action,
            )
            for a in health.alerts
        ],
        metrics=HealthMetricsOut(
            avg_task_latency_ms=m.avg_task_latency_ms if m else 0.0,
            p95_latency_ms=m.p95_latency_ms if m else 0.0,
            task_throughput_rpm=m.task_throughput_rpm if m else 0.0,
            failure_rate=m.failure_rate if m else 0.0,
            retry_rate=m.retry_rate if m else 0.0,
            queue_depth_pct=m.queue_depth_pct if m else 0.0,
            api_pressure=m.api_pressure if m else 0.0,
            total_tasks=m.total_tasks if m else 0,
            failed_tasks=m.failed_tasks if m else 0,
            retried_tasks=m.retried_tasks if m else 0,
        ),
        drift_detected=health.drift_detected,
        drift_details=health.drift_details,
        bottlenecks=health.bottlenecks,
        explanation=health.explanation,
        generated_at=_now(),
    )


# ── POST /recovery/run ─────────────────────────────────────────────────────────

@router.post(
    "/recovery/run",
    response_model=RecoveryPlanOut,
    summary="Run failure recovery for failed tasks",
)
async def run_recovery(
    body: RunRecoveryRequest,
    channel_id: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> RecoveryPlanOut:
    await _channel_or_404(channel_id, db)

    # Fetch failed tasks
    q = (
        select(ExecutionTask)
        .where(
            ExecutionTask.channel_id == channel_id,
            ExecutionTask.status == "failed",
        )
        .order_by(desc(ExecutionTask.created_at))
        .limit(100)
    )
    if body.failed_task_ids:
        q = q.where(ExecutionTask.task_id.in_(body.failed_task_ids))
    r = await db.execute(q)
    failed_tasks = list(r.scalars().all())

    # Total tasks for cascade rate
    total_r = await db.execute(
        select(func.count()).select_from(ExecutionTask)
        .where(ExecutionTask.channel_id == channel_id)
    )
    total_count = total_r.scalar() or 1

    failed_dicts = [
        {
            "task_id":     t.task_id,
            "task_type":   t.task_type,
            "retry_count": t.retry_count,
            "error":       t.error,
        }
        for t in failed_tasks
    ]

    plan = recovery_engine.plan_recovery(
        channel_id=channel_id,
        failed_tasks=failed_dicts,
        total_tasks=total_count,
    )

    # Re-queue recoverable tasks
    engine = execution_queue.get_engine()
    for record in plan.recoverable:
        task_rec = next((t for t in failed_tasks if t.task_id == record.task_id), None)
        if task_rec:
            try:
                await engine.enqueue(
                    channel_id=channel_id,
                    task_type=task_rec.task_type,
                    payload=task_rec.payload or {},
                    priority=execution_queue.Priority.HIGH,
                )
            except OverflowError:
                logger.warning("[Recovery] Queue full — skipping re-queue for task=%s", record.task_id)

    # Persist recovery log
    rec = RecoveryLog(
        plan_id=plan.plan_id,
        channel_id=channel_id,
        total_failed=plan.total_failed,
        recoverable_count=len(plan.recoverable),
        isolated_count=len(plan.isolated),
        escalated_count=len(plan.escalated),
        cascade_detected=plan.cascade_detected,
        abort_recovery=plan.abort_recovery,
        estimated_recovery_seconds=plan.estimated_recovery_seconds,
        records=[r.to_dict() for r in plan.recoverable + plan.isolated + plan.escalated],
        explanation=plan.explanation,
        raw_payload=plan.to_dict(),
    )
    db.add(rec)
    await db.commit()

    def _to_record_out(r) -> RecoveryRecordOut:
        return RecoveryRecordOut(
            recovery_id=r.recovery_id,
            task_id=r.task_id,
            task_type=r.task_type,
            channel_id=r.channel_id,
            action=r.action.value,
            attempt_number=r.attempt_number,
            backoff_seconds=r.backoff_seconds,
            rationale=r.rationale,
            created_at=r.created_at,
        )

    return RecoveryPlanOut(
        plan_id=plan.plan_id,
        channel_id=plan.channel_id,
        total_failed=plan.total_failed,
        recoverable=[_to_record_out(r) for r in plan.recoverable],
        isolated=[_to_record_out(r) for r in plan.isolated],
        skipped=[_to_record_out(r) for r in plan.skipped],
        escalated=[_to_record_out(r) for r in plan.escalated],
        cascade_detected=plan.cascade_detected,
        cascade_details=plan.cascade_details,
        abort_recovery=plan.abort_recovery,
        estimated_recovery_seconds=plan.estimated_recovery_seconds,
        explanation=plan.explanation,
        generated_at=_now(),
    )


# ── GET /metrics ───────────────────────────────────────────────────────────────

@router.get(
    "/metrics",
    response_model=OperationalMetricsOut,
    summary="Aggregated operational metrics",
)
async def get_metrics(
    db: AsyncSession = Depends(get_db),
) -> OperationalMetricsOut:
    # Aggregate task stats
    def _count(status: str):
        return select(func.count()).select_from(ExecutionTask).where(
            ExecutionTask.status == status
        )

    results = await asyncio.gather(
        db.execute(select(func.count()).select_from(WorkflowRun)),
        db.execute(select(func.count()).select_from(ExecutionTask)),
        db.execute(_count("pending")),
        db.execute(_count("running")),
        db.execute(_count("done")),
        db.execute(_count("failed")),
        db.execute(select(func.count()).select_from(PipelineState).where(
            PipelineState.health_label != "failed"
        )),
        db.execute(select(func.count()).select_from(AlertRecord).where(
            AlertRecord.resolved == False  # noqa: E712
        )),
        db.execute(select(func.count()).select_from(AlertRecord).where(
            AlertRecord.resolved == False, AlertRecord.severity == "critical"  # noqa: E712
        )),
        db.execute(select(func.count()).select_from(AlertRecord).where(
            AlertRecord.resolved == False, AlertRecord.severity == "warning"  # noqa: E712
        )),
    )

    (wf_r, task_r, pend_r, run_r, done_r, fail_r,
     pipe_r, unres_r, crit_r, warn_r) = results

    total_wf    = wf_r.scalar()   or 0
    total_tasks = task_r.scalar() or 0
    pending     = pend_r.scalar() or 0
    running     = run_r.scalar()  or 0
    done        = done_r.scalar() or 0
    failed      = fail_r.scalar() or 0
    active_pipe = pipe_r.scalar() or 0
    unresolved  = unres_r.scalar() or 0
    critical    = crit_r.scalar() or 0
    warning     = warn_r.scalar() or 0

    engine = execution_queue.get_engine()
    snap   = engine.snapshot()

    tasks = await _recent_tasks(db, limit=100)
    health = observability.assess(_task_dicts(tasks), snap.to_dict())

    return OperationalMetricsOut(
        total_workflow_runs=total_wf,
        total_tasks=total_tasks,
        tasks_pending=pending,
        tasks_running=running,
        tasks_done=done,
        tasks_failed=failed,
        active_pipelines=active_pipe,
        unresolved_alerts=unresolved,
        critical_alerts=critical,
        warning_alerts=warning,
        queue_depth_pct=snap.depth_pct,
        overall_health_score=health.health_score,
        overall_health_label=health.health_label,
        generated_at=_now(),
    )


# ── GET /channels/{channel_id}/consensus ──────────────────────────────────────

@router.get(
    "/channels/{channel_id}/consensus",
    response_model=OperationalConsensusOut,
    summary="Operational consensus — execution urgency and infrastructure priorities",
)
async def get_operational_consensus(
    channel_id: str,
    horizon_days: int = Query(30, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> OperationalConsensusOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)

    # Build workflow plan for this channel
    loop = asyncio.get_event_loop()
    plan = await loop.run_in_executor(
        None,
        lambda: workflow_orchestrator.plan(channel_id=channel_id, platform=platform),
    )

    # Queue snapshot
    engine = execution_queue.get_engine()
    snap   = engine.snapshot()

    # Health assessment
    tasks = await _recent_tasks(db)
    health = observability.assess(_task_dicts(tasks), snap.to_dict())

    # Failed tasks for this channel
    failed_r = await db.execute(
        select(func.count()).select_from(ExecutionTask)
        .where(
            ExecutionTask.channel_id == channel_id,
            ExecutionTask.status == "failed",
        )
    )
    failed_count = failed_r.scalar() or 0

    # Recovery cascade risk
    total_r = await db.execute(
        select(func.count()).select_from(ExecutionTask)
        .where(ExecutionTask.channel_id == channel_id)
    )
    total_count = total_r.scalar() or 1
    cascade_risk = (failed_count / total_count) >= 0.50 if total_count > 0 else False

    # Resource allocation for this channel
    alloc = resource_coordinator.allocate([
        {"channel_id": channel_id, "platform": platform, "priority": "medium", "requested_rpm": 10}
    ])

    # Execution urgency
    crit = sum(1 for a in health.alerts if a.severity == "critical")
    if cascade_risk or crit >= 2:
        urgency = "critical"
    elif crit == 1 or snap.is_overloaded:
        urgency = "high"
    elif health.health_score < 0.70:
        urgency = "medium"
    else:
        urgency = "low"

    top_bottleneck = health.bottlenecks[0] if health.bottlenecks else None

    recommended_action = (
        "Run recovery immediately — cascade risk detected." if cascade_risk else
        "Drain queue before accepting new tasks." if snap.is_overloaded else
        "Reduce concurrency — critical latency detected." if any(
            a.category == "latency" and a.severity == "critical" for a in health.alerts
        ) else
        "Monitor — no immediate action required."
    )

    return OperationalConsensusOut(
        channel_id=channel_id,
        platform=platform,
        workflow_stage_count=plan.stage_count,
        execution_order=plan.execution_order,
        active_phase=plan.execution_order[0][0] if plan.execution_order else None,
        queue_depth_pct=snap.depth_pct,
        is_queue_overloaded=snap.is_overloaded,
        health_score=health.health_score,
        health_label=health.health_label,
        critical_alerts=crit,
        warning_alerts=sum(1 for a in health.alerts if a.severity == "warning"),
        global_resource_utilization=alloc.global_utilization,
        is_resource_overloaded=alloc.is_globally_overloaded,
        failed_tasks_recoverable=min(failed_count, 50),
        cascade_risk=cascade_risk,
        execution_urgency=urgency,
        top_bottleneck=top_bottleneck,
        recommended_action=recommended_action,
        generated_at=_now(),
    )
