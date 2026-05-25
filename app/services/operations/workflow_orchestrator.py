"""
Workflow Orchestrator — operational execution pipeline coordinator.

Coordinates multi-stage execution workflows, resolves stage dependencies,
and produces an ordered execution plan without running side-effects.

Design:
  - Pure plan generation: no DB access, no side-effects
  - Dependency-aware DAG resolution (topological sort)
  - Retry-safe: every stage is idempotent by design
  - Explainable orchestration: each stage carries rationale
  - Safety: cooldown enforcement, conflict detection
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_PARALLEL_STAGES = 3        # never run more than 3 stages concurrently
_DEFAULT_RETRY_LIMIT = 3        # per-stage retry cap
_COOLDOWN_SECONDS    = 300      # minimum gap between same-stage re-runs (5 min)


class WorkflowStage(str, Enum):
    ANALYTICS_COLLECTION   = "analytics_collection"
    INTELLIGENCE_ANALYSIS  = "intelligence_analysis"
    RECOMMENDATION_GEN     = "recommendation_generation"
    ADAPTIVE_REFRESH       = "adaptive_refresh"
    PREDICTIVE_FORECASTING = "predictive_forecasting"
    STRATEGY_PLANNING      = "strategy_planning"
    VARIANT_GENERATION     = "variant_generation"
    OPTIMIZATION_LOOP      = "optimization_loop"


# Stage execution order and dependencies
_STAGE_DEPS: Dict[WorkflowStage, List[WorkflowStage]] = {
    WorkflowStage.ANALYTICS_COLLECTION:   [],
    WorkflowStage.INTELLIGENCE_ANALYSIS:  [WorkflowStage.ANALYTICS_COLLECTION],
    WorkflowStage.RECOMMENDATION_GEN:     [WorkflowStage.INTELLIGENCE_ANALYSIS],
    WorkflowStage.ADAPTIVE_REFRESH:       [WorkflowStage.RECOMMENDATION_GEN],
    WorkflowStage.PREDICTIVE_FORECASTING: [WorkflowStage.INTELLIGENCE_ANALYSIS],
    WorkflowStage.STRATEGY_PLANNING:      [WorkflowStage.PREDICTIVE_FORECASTING,
                                           WorkflowStage.ADAPTIVE_REFRESH],
    WorkflowStage.VARIANT_GENERATION:     [WorkflowStage.STRATEGY_PLANNING],
    WorkflowStage.OPTIMIZATION_LOOP:      [WorkflowStage.VARIANT_GENERATION],
}

_STAGE_DURATION_ESTIMATE: Dict[WorkflowStage, int] = {
    WorkflowStage.ANALYTICS_COLLECTION:   30,
    WorkflowStage.INTELLIGENCE_ANALYSIS:  20,
    WorkflowStage.RECOMMENDATION_GEN:     15,
    WorkflowStage.ADAPTIVE_REFRESH:       10,
    WorkflowStage.PREDICTIVE_FORECASTING: 25,
    WorkflowStage.STRATEGY_PLANNING:      20,
    WorkflowStage.VARIANT_GENERATION:     60,
    WorkflowStage.OPTIMIZATION_LOOP:      45,
}


@dataclass
class StageSpec:
    stage: WorkflowStage
    dependencies: List[WorkflowStage]
    estimated_seconds: int
    priority: int               # lower = higher priority
    can_run_parallel: bool
    retry_limit: int
    rationale: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage":              self.stage.value,
            "dependencies":       [d.value for d in self.dependencies],
            "estimated_seconds":  self.estimated_seconds,
            "priority":           self.priority,
            "can_run_parallel":   self.can_run_parallel,
            "retry_limit":        self.retry_limit,
            "rationale":          self.rationale,
        }


@dataclass
class WorkflowPlan:
    workflow_id: str
    channel_id: str
    platform: str
    stages: List[StageSpec] = field(default_factory=list)
    execution_order: List[List[str]] = field(default_factory=list)  # parallel batches
    total_estimated_seconds: int = 0
    stage_count: int = 0
    has_conflicts: bool = False
    conflict_details: List[str] = field(default_factory=list)
    cooldown_violations: List[str] = field(default_factory=list)
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "workflow_id":              self.workflow_id,
            "channel_id":               self.channel_id,
            "platform":                 self.platform,
            "stages":                   [s.to_dict() for s in self.stages],
            "execution_order":          self.execution_order,
            "total_estimated_seconds":  self.total_estimated_seconds,
            "stage_count":              self.stage_count,
            "has_conflicts":            self.has_conflicts,
            "conflict_details":         self.conflict_details,
            "cooldown_violations":      self.cooldown_violations,
            "explanation":              self.explanation,
        }


# ── Topological sort ──────────────────────────────────────────────────────────

def _topo_batches(stages: List[WorkflowStage]) -> List[List[WorkflowStage]]:
    """Group stages into parallel-safe execution batches via Kahn's algorithm."""
    stage_set: Set[WorkflowStage] = set(stages)
    in_deg: Dict[WorkflowStage, int] = {s: 0 for s in stage_set}
    for s in stage_set:
        for dep in _STAGE_DEPS.get(s, []):
            if dep in stage_set:
                in_deg[s] += 1

    batches: List[List[WorkflowStage]] = []
    remaining = set(stage_set)
    while remaining:
        batch = [s for s in remaining if in_deg[s] == 0]
        if not batch:
            break  # cycle guard — shouldn't happen with this DAG
        # Respect parallel limit
        batch = batch[:_MAX_PARALLEL_STAGES]
        batches.append(batch)
        for s in batch:
            remaining.remove(s)
            for other in remaining:
                if s in _STAGE_DEPS.get(other, []):
                    in_deg[other] -= 1
    return batches


def _check_cooldowns(
    requested_stages: List[WorkflowStage],
    last_run_timestamps: Dict[str, float],
    now_ts: float,
) -> List[str]:
    violations = []
    for s in requested_stages:
        last = last_run_timestamps.get(s.value, 0.0)
        elapsed = now_ts - last
        if elapsed < _COOLDOWN_SECONDS:
            remaining = int(_COOLDOWN_SECONDS - elapsed)
            violations.append(
                f"{s.value}: cooldown active — {remaining}s remaining "
                f"(min gap: {_COOLDOWN_SECONDS}s)."
            )
    return violations


# ── Public API ────────────────────────────────────────────────────────────────

def plan(
    channel_id: str,
    platform: str,
    requested_stages: Optional[List[str]] = None,
    last_run_timestamps: Optional[Dict[str, float]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> WorkflowPlan:
    """
    Generate an ordered workflow execution plan.
    Returns WorkflowPlan (pure, no DB writes).

    Args:
        channel_id: target channel
        platform: platform string
        requested_stages: subset of WorkflowStage values to run (None = all)
        last_run_timestamps: {stage_value: unix_timestamp} for cooldown checks
        context: optional operational context signals
    """
    import uuid
    workflow_id = str(uuid.uuid4())[:8]
    now_ts = datetime.now(timezone.utc).timestamp()
    lrt = last_run_timestamps or {}
    ctx = context or {}

    # Resolve requested stages
    if requested_stages:
        try:
            stages = [WorkflowStage(s) for s in requested_stages]
        except ValueError as exc:
            stages = list(WorkflowStage)
            logger.warning("[WorkflowOrchestrator] Unknown stage in request: %s", exc)
    else:
        stages = list(WorkflowStage)

    # Safety: check cooldowns
    cooldown_violations = _check_cooldowns(stages, lrt, now_ts)
    # Remove stages still in cooldown from active plan
    cooldown_set = {v.split(":")[0].strip() for v in cooldown_violations}
    active_stages = [s for s in stages if s.value not in cooldown_set]

    # Build stage specs
    priority_map = {
        WorkflowStage.ANALYTICS_COLLECTION:   1,
        WorkflowStage.INTELLIGENCE_ANALYSIS:  2,
        WorkflowStage.RECOMMENDATION_GEN:     3,
        WorkflowStage.ADAPTIVE_REFRESH:       3,
        WorkflowStage.PREDICTIVE_FORECASTING: 3,
        WorkflowStage.STRATEGY_PLANNING:      4,
        WorkflowStage.VARIANT_GENERATION:     5,
        WorkflowStage.OPTIMIZATION_LOOP:      6,
    }

    rationale_map = {
        WorkflowStage.ANALYTICS_COLLECTION:   "Foundation: all downstream stages depend on fresh analytics.",
        WorkflowStage.INTELLIGENCE_ANALYSIS:  "Derives patterns and signals from analytics data.",
        WorkflowStage.RECOMMENDATION_GEN:     "Generates actionable recommendations from intelligence signals.",
        WorkflowStage.ADAPTIVE_REFRESH:       "Updates adaptive profiles using new recommendations.",
        WorkflowStage.PREDICTIVE_FORECASTING: "Forecasts future performance from current trajectory.",
        WorkflowStage.STRATEGY_PLANNING:      "Synthesizes adaptive and predictive outputs into strategy.",
        WorkflowStage.VARIANT_GENERATION:     "Generates content variants aligned with strategy.",
        WorkflowStage.OPTIMIZATION_LOOP:      "Applies optimization feedback from variant performance.",
    }

    stage_specs = [
        StageSpec(
            stage=s,
            dependencies=[d for d in _STAGE_DEPS.get(s, []) if d in set(active_stages)],
            estimated_seconds=_STAGE_DURATION_ESTIMATE.get(s, 30),
            priority=priority_map.get(s, 9),
            can_run_parallel=len(_STAGE_DEPS.get(s, [])) == 0 or priority_map.get(s, 9) <= 3,
            retry_limit=_DEFAULT_RETRY_LIMIT,
            rationale=rationale_map.get(s, ""),
        )
        for s in active_stages
    ]
    stage_specs.sort(key=lambda ss: ss.priority)

    # Build parallel-safe execution batches
    batches = _topo_batches(active_stages)
    execution_order = [[s.value for s in batch] for batch in batches]

    # Estimate total time (sequential fallback: sum of longest in each batch)
    total_secs = sum(
        max((_STAGE_DURATION_ESTIMATE.get(s, 30) for s in batch), default=0)
        for batch in batches
    )

    # Conflict detection: check for stages that share exclusive resources
    conflicts: List[str] = []
    if (WorkflowStage.VARIANT_GENERATION in active_stages
            and WorkflowStage.OPTIMIZATION_LOOP in active_stages):
        if not any(WorkflowStage.STRATEGY_PLANNING in batch for batch in batches[:-1]):
            conflicts.append(
                "variant_generation and optimization_loop require strategy_planning to complete first."
            )

    wp = WorkflowPlan(
        workflow_id=workflow_id,
        channel_id=channel_id,
        platform=platform,
        stages=stage_specs,
        execution_order=execution_order,
        total_estimated_seconds=total_secs,
        stage_count=len(active_stages),
        has_conflicts=bool(conflicts),
        conflict_details=conflicts,
        cooldown_violations=cooldown_violations,
        explanation=(
            f"Workflow {workflow_id}: {len(active_stages)} stages across "
            f"{len(batches)} execution batches (~{total_secs}s). "
            + (f"{len(cooldown_violations)} stages skipped (cooldown). " if cooldown_violations else "")
            + (f"{len(conflicts)} conflict(s) detected." if conflicts else "No conflicts.")
        ),
    )

    logger.debug(
        "[WorkflowOrchestrator] workflow=%s channel=%s stages=%d batches=%d",
        workflow_id, channel_id, len(active_stages), len(batches),
    )
    return wp
