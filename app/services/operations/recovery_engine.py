"""
Failure Recovery Engine — interrupted workflow recovery coordinator.

Recovers failed execution tasks, replays interrupted pipelines,
restores operational consistency, and isolates cascading failures.

Design:
  - Pure recovery planning: no DB access
  - Replay-safe: idempotent recovery records with unique recovery IDs
  - Cascade isolation: aborts recovery if failure spread exceeds threshold
  - Audit trail: every recovery action is logged with rationale
  - Anti-thrash: exponential backoff prevents retry storms
"""
from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_RECOVERY_ATTEMPTS = 3        # abort after this many recovery cycles
_CASCADE_THRESHOLD     = 0.50     # abort if > 50% of tasks failed (cascade guard)
_BACKOFF_BASE          = 3.0      # seconds; exponential backoff multiplier
_MAX_BACKOFF_SECONDS   = 300      # cap backoff at 5 minutes


class RecoveryAction(str, Enum):
    RETRY        = "retry"
    SKIP         = "skip"
    ISOLATE      = "isolate"
    ESCALATE     = "escalate"
    ABORT        = "abort"


@dataclass
class RecoveryRecord:
    recovery_id:   str
    task_id:       str
    task_type:     str
    channel_id:    str
    action:        RecoveryAction
    attempt_number: int
    backoff_seconds: float
    rationale:     str
    created_at:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "recovery_id":    self.recovery_id,
            "task_id":        self.task_id,
            "task_type":      self.task_type,
            "channel_id":     self.channel_id,
            "action":         self.action.value,
            "attempt_number": self.attempt_number,
            "backoff_seconds": round(self.backoff_seconds, 1),
            "rationale":      self.rationale,
            "created_at":     self.created_at,
        }


@dataclass
class RecoveryPlan:
    plan_id:          str
    channel_id:       str
    total_failed:     int
    recoverable:      List[RecoveryRecord]
    isolated:         List[RecoveryRecord]
    skipped:          List[RecoveryRecord]
    escalated:        List[RecoveryRecord]
    cascade_detected: bool
    cascade_details:  str
    abort_recovery:   bool
    estimated_recovery_seconds: float
    explanation:      str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id":           self.plan_id,
            "channel_id":        self.channel_id,
            "total_failed":      self.total_failed,
            "recoverable":       [r.to_dict() for r in self.recoverable],
            "isolated":          [r.to_dict() for r in self.isolated],
            "skipped":           [r.to_dict() for r in self.skipped],
            "escalated":         [r.to_dict() for r in self.escalated],
            "cascade_detected":  self.cascade_detected,
            "cascade_details":   self.cascade_details,
            "abort_recovery":    self.abort_recovery,
            "estimated_recovery_seconds": round(self.estimated_recovery_seconds, 1),
            "explanation":       self.explanation,
        }


# ── Recovery logic ────────────────────────────────────────────────────────────

def _backoff(attempt: int) -> float:
    return min(_BACKOFF_BASE ** attempt, _MAX_BACKOFF_SECONDS)


def _classify_failed_task(
    task: Dict[str, Any],
    total_tasks: int,
    global_failure_rate: float,
) -> RecoveryAction:
    """Decide recovery action for a single failed task."""
    retry_count = task.get("retry_count", 0)
    task_type   = task.get("task_type", "")
    error       = task.get("error", "") or ""

    # Cascade guard: abort if systemic failure
    if global_failure_rate >= _CASCADE_THRESHOLD:
        return RecoveryAction.ABORT

    # Exceeded retry cap → isolate
    if retry_count >= _MAX_RECOVERY_ATTEMPTS:
        return RecoveryAction.ISOLATE

    # Non-retryable error patterns
    non_retryable = ("auth", "forbidden", "invalid_input", "not_found", "quota_exceeded")
    if any(kw in error.lower() for kw in non_retryable):
        return RecoveryAction.ESCALATE

    # Transient errors → retry
    return RecoveryAction.RETRY


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Public API ────────────────────────────────────────────────────────────────

def plan_recovery(
    channel_id: str,
    failed_tasks: List[Dict[str, Any]],
    total_tasks: int,
) -> RecoveryPlan:
    """
    Build a recovery plan for a set of failed tasks.
    Returns RecoveryPlan (pure, no DB writes).

    Args:
        channel_id: target channel
        failed_tasks: list of failed task dicts (task_id, task_type, retry_count, error)
        total_tasks: total tasks in the run (for cascade rate calculation)
    """
    plan_id = str(uuid.uuid4())[:8]
    n_failed = len(failed_tasks)
    failure_rate = n_failed / max(total_tasks, 1)

    cascade_detected = failure_rate >= _CASCADE_THRESHOLD
    cascade_details  = (
        f"Cascade detected: {failure_rate:.0%} of tasks failed "
        f"({n_failed}/{total_tasks}). Recovery aborted to prevent thrashing."
        if cascade_detected else ""
    )

    recoverable: List[RecoveryRecord] = []
    isolated:    List[RecoveryRecord] = []
    skipped:     List[RecoveryRecord] = []
    escalated:   List[RecoveryRecord] = []

    for task in failed_tasks:
        action = _classify_failed_task(task, total_tasks, failure_rate)
        attempt = task.get("retry_count", 0)
        backoff = _backoff(attempt)
        task_id  = task.get("task_id", "unknown")
        task_type = task.get("task_type", "unknown")

        record = RecoveryRecord(
            recovery_id=str(uuid.uuid4())[:8],
            task_id=task_id,
            task_type=task_type,
            channel_id=channel_id,
            action=action,
            attempt_number=attempt + 1,
            backoff_seconds=backoff if action == RecoveryAction.RETRY else 0.0,
            rationale=_rationale(action, attempt, task.get("error"), failure_rate),
            created_at=_now_iso(),
        )

        if action == RecoveryAction.RETRY:
            recoverable.append(record)
        elif action == RecoveryAction.ISOLATE:
            isolated.append(record)
        elif action == RecoveryAction.SKIP:
            skipped.append(record)
        elif action in (RecoveryAction.ESCALATE, RecoveryAction.ABORT):
            escalated.append(record)

    total_backoff = sum(r.backoff_seconds for r in recoverable)

    rp = RecoveryPlan(
        plan_id=plan_id,
        channel_id=channel_id,
        total_failed=n_failed,
        recoverable=recoverable,
        isolated=isolated,
        skipped=skipped,
        escalated=escalated,
        cascade_detected=cascade_detected,
        cascade_details=cascade_details,
        abort_recovery=cascade_detected,
        estimated_recovery_seconds=total_backoff,
        explanation=(
            f"Recovery plan {plan_id}: {n_failed} failed tasks. "
            f"{len(recoverable)} retry, {len(isolated)} isolated, "
            f"{len(escalated)} escalated. "
            + (f"CASCADE DETECTED — recovery aborted." if cascade_detected else
               f"Est. recovery time: {total_backoff:.0f}s.")
        ),
    )

    logger.info(
        "[RecoveryEngine] plan=%s channel=%s failed=%d recoverable=%d cascade=%s",
        plan_id, channel_id, n_failed, len(recoverable), cascade_detected,
    )
    return rp


def _rationale(
    action: RecoveryAction,
    attempt: int,
    error: Optional[str],
    failure_rate: float,
) -> str:
    if action == RecoveryAction.RETRY:
        return f"Transient failure on attempt {attempt}. Backoff applied before retry."
    if action == RecoveryAction.ISOLATE:
        return f"Exceeded {_MAX_RECOVERY_ATTEMPTS} attempts. Stage isolated to prevent thrashing."
    if action == RecoveryAction.ESCALATE:
        return f"Non-retryable error detected ({error!r}). Requires human intervention."
    if action == RecoveryAction.ABORT:
        return f"Cascade failure rate {failure_rate:.0%} exceeds threshold. Aborting recovery."
    return "Skipped — low priority, downstream unaffected."
