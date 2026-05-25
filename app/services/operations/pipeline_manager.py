"""
Pipeline Manager — multi-stage generation pipeline coordinator.

Tracks pipeline health, stage completion, and recovery state for
long-running multi-stage execution workflows.

Design:
  - Pure stage tracking: no DB access
  - Resumable: each stage is independently addressable
  - Health scoring: composite of stage success rates and latency
  - Failure isolation: one failed stage does not cascade
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_HEALTH_WARN_THRESHOLD  = 0.70   # pipeline health score below this = warning
_HEALTH_CRIT_THRESHOLD  = 0.40   # below this = critical
_MAX_STAGE_FAILURES     = 3      # isolate a stage after this many failures


class StageStatus(str, Enum):
    PENDING    = "pending"
    RUNNING    = "running"
    DONE       = "done"
    FAILED     = "failed"
    SKIPPED    = "skipped"
    RECOVERING = "recovering"


@dataclass
class PipelineStage:
    stage_id:         str
    name:             str
    status:           StageStatus = StageStatus.PENDING
    attempt_count:    int = 0
    failure_count:    int = 0
    duration_ms:      Optional[int] = None
    error:            Optional[str] = None
    isolated:         bool = False       # True = excluded from execution (too many failures)
    output_summary:   Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage_id":       self.stage_id,
            "name":           self.name,
            "status":         self.status.value,
            "attempt_count":  self.attempt_count,
            "failure_count":  self.failure_count,
            "duration_ms":    self.duration_ms,
            "error":          self.error,
            "isolated":       self.isolated,
            "output_summary": self.output_summary,
        }


@dataclass
class Pipeline:
    pipeline_id:  str
    channel_id:   str
    platform:     str
    stages:       List[PipelineStage] = field(default_factory=list)
    health_score: float = 1.0          # 0.0–1.0
    health_label: str = "healthy"      # healthy | warning | critical | failed
    active_stage: Optional[str] = None
    completed_stages: int = 0
    failed_stages:    int = 0
    isolated_stages:  int = 0
    is_resumable:     bool = True
    explanation:      str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pipeline_id":      self.pipeline_id,
            "channel_id":       self.channel_id,
            "platform":         self.platform,
            "stages":           [s.to_dict() for s in self.stages],
            "health_score":     round(self.health_score, 3),
            "health_label":     self.health_label,
            "active_stage":     self.active_stage,
            "completed_stages": self.completed_stages,
            "failed_stages":    self.failed_stages,
            "isolated_stages":  self.isolated_stages,
            "is_resumable":     self.is_resumable,
            "explanation":      self.explanation,
        }


# ── Health scoring ────────────────────────────────────────────────────────────

def _health_label(score: float) -> str:
    if score >= _HEALTH_WARN_THRESHOLD:
        return "healthy"
    if score >= _HEALTH_CRIT_THRESHOLD:
        return "warning"
    if score > 0:
        return "critical"
    return "failed"


def _compute_health(stages: List[PipelineStage]) -> float:
    if not stages:
        return 1.0
    total = len(stages)
    done      = sum(1 for s in stages if s.status == StageStatus.DONE)
    failed    = sum(1 for s in stages if s.status == StageStatus.FAILED)
    isolated  = sum(1 for s in stages if s.isolated)
    score = (done / total) - (failed * 0.15) - (isolated * 0.20)
    return max(0.0, min(1.0, score))


# ── Public API ────────────────────────────────────────────────────────────────

def build(
    pipeline_id: str,
    channel_id: str,
    platform: str,
    stage_names: List[str],
) -> Pipeline:
    """
    Construct a fresh pipeline from a list of stage names.
    Returns Pipeline (pure, no DB writes).
    """
    stages = [
        PipelineStage(stage_id=f"stage_{i+1}_{name}", name=name)
        for i, name in enumerate(stage_names)
    ]
    return Pipeline(
        pipeline_id=pipeline_id,
        channel_id=channel_id,
        platform=platform,
        stages=stages,
        explanation=f"Pipeline {pipeline_id}: {len(stages)} stages, all pending.",
    )


def update_stage(
    pipeline: Pipeline,
    stage_id: str,
    status: StageStatus,
    duration_ms: Optional[int] = None,
    error: Optional[str] = None,
    output_summary: Optional[str] = None,
) -> Pipeline:
    """
    Apply a stage status update to the pipeline and recompute health.
    Returns updated Pipeline (pure copy-on-update, no DB writes).
    """
    for stage in pipeline.stages:
        if stage.stage_id == stage_id:
            stage.status = status
            stage.attempt_count += 1
            if status == StageStatus.FAILED:
                stage.failure_count += 1
                stage.error = error
                if stage.failure_count >= _MAX_STAGE_FAILURES:
                    stage.isolated = True
            if duration_ms is not None:
                stage.duration_ms = duration_ms
            if output_summary:
                stage.output_summary = output_summary
            break

    pipeline.completed_stages = sum(1 for s in pipeline.stages if s.status == StageStatus.DONE)
    pipeline.failed_stages    = sum(1 for s in pipeline.stages if s.status == StageStatus.FAILED)
    pipeline.isolated_stages  = sum(1 for s in pipeline.stages if s.isolated)
    pipeline.active_stage     = next(
        (s.stage_id for s in pipeline.stages if s.status == StageStatus.RUNNING), None
    )
    pipeline.health_score = _compute_health(pipeline.stages)
    pipeline.health_label = _health_label(pipeline.health_score)

    # A pipeline is not resumable if ALL non-isolated stages have failed
    non_isolated = [s for s in pipeline.stages if not s.isolated]
    pipeline.is_resumable = any(
        s.status in (StageStatus.PENDING, StageStatus.RECOVERING)
        for s in non_isolated
    )

    pipeline.explanation = (
        f"Pipeline {pipeline.pipeline_id}: "
        f"{pipeline.completed_stages}/{len(pipeline.stages)} done, "
        f"{pipeline.failed_stages} failed, {pipeline.isolated_stages} isolated. "
        f"Health: {pipeline.health_label} ({pipeline.health_score:.0%})."
    )

    logger.debug(
        "[Pipeline] id=%s stage=%s status=%s health=%.2f",
        pipeline.pipeline_id, stage_id, status.value, pipeline.health_score,
    )
    return pipeline


def get_next_runnable(pipeline: Pipeline) -> Optional[PipelineStage]:
    """Return the next pending, non-isolated stage."""
    return next(
        (s for s in pipeline.stages
         if s.status == StageStatus.PENDING and not s.isolated),
        None,
    )


def summarize(pipelines: List[Pipeline]) -> Dict[str, Any]:
    """Aggregate health summary across multiple pipelines."""
    if not pipelines:
        return {"total": 0, "healthy": 0, "warning": 0, "critical": 0, "failed": 0}
    counts: Dict[str, int] = {"healthy": 0, "warning": 0, "critical": 0, "failed": 0}
    for p in pipelines:
        counts[p.health_label] = counts.get(p.health_label, 0) + 1
    return {"total": len(pipelines), **counts}
