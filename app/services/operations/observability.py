"""
Monitoring & Observability — operational health and diagnostics engine.

Aggregates execution metrics, detects operational drift, and surfaces
infrastructure warnings. Pure computation over serialized operational records.

Design:
  - Pure function: receives raw metrics dicts, returns health state
  - No DB access: routes pass in the data
  - Explainable alerts with severity levels
  - Drift detection: compares recent vs baseline windows
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Thresholds ────────────────────────────────────────────────────────────────
_LATENCY_WARN_MS    = 5_000     # warn if avg task latency > 5s
_LATENCY_CRIT_MS    = 30_000    # critical if > 30s
_FAILURE_RATE_WARN  = 0.10      # warn if failure rate > 10%
_FAILURE_RATE_CRIT  = 0.25      # critical if > 25%
_RETRY_RATE_WARN    = 0.15      # warn if retry rate > 15%
_QUEUE_DEPTH_WARN   = 0.70      # warn if queue depth > 70%
_QUEUE_DEPTH_CRIT   = 0.90      # critical if > 90%
_API_PRESSURE_WARN  = 0.75      # warn if API utilization > 75%
_API_PRESSURE_CRIT  = 0.90      # critical if > 90%


class AlertSeverity:
    INFO     = "info"
    WARNING  = "warning"
    CRITICAL = "critical"


@dataclass
class OperationalAlert:
    alert_id:    str
    severity:    str
    category:    str      # latency | failure_rate | queue | api_pressure | retry | drift
    message:     str
    metric_name: str
    value:       float
    threshold:   float
    recommended_action: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "alert_id":           self.alert_id,
            "severity":           self.severity,
            "category":           self.category,
            "message":            self.message,
            "metric_name":        self.metric_name,
            "value":              round(self.value, 4),
            "threshold":          round(self.threshold, 4),
            "recommended_action": self.recommended_action,
        }


@dataclass
class HealthMetrics:
    avg_task_latency_ms:  float
    p95_latency_ms:       float
    task_throughput_rpm:  float    # tasks per minute
    failure_rate:         float
    retry_rate:           float
    queue_depth_pct:      float
    api_pressure:         float
    total_tasks:          int
    failed_tasks:         int
    retried_tasks:        int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "avg_task_latency_ms":  round(self.avg_task_latency_ms, 1),
            "p95_latency_ms":       round(self.p95_latency_ms, 1),
            "task_throughput_rpm":  round(self.task_throughput_rpm, 2),
            "failure_rate":         round(self.failure_rate, 4),
            "retry_rate":           round(self.retry_rate, 4),
            "queue_depth_pct":      round(self.queue_depth_pct, 4),
            "api_pressure":         round(self.api_pressure, 4),
            "total_tasks":          self.total_tasks,
            "failed_tasks":         self.failed_tasks,
            "retried_tasks":        self.retried_tasks,
        }


@dataclass
class OperationalHealth:
    health_score:     float         # 0.0–1.0
    health_label:     str           # healthy | degraded | critical | down
    alerts:           List[OperationalAlert] = field(default_factory=list)
    metrics:          Optional[HealthMetrics] = None
    drift_detected:   bool = False
    drift_details:    List[str] = field(default_factory=list)
    bottlenecks:      List[str] = field(default_factory=list)
    explanation:      str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "health_score":   round(self.health_score, 3),
            "health_label":   self.health_label,
            "alerts":         [a.to_dict() for a in self.alerts],
            "metrics":        self.metrics.to_dict() if self.metrics else {},
            "drift_detected": self.drift_detected,
            "drift_details":  self.drift_details,
            "bottlenecks":    self.bottlenecks,
            "explanation":    self.explanation,
        }


# ── Alert factory ─────────────────────────────────────────────────────────────

_alert_counter = 0

def _alert(
    severity: str, category: str, message: str,
    metric: str, value: float, threshold: float, action: str,
) -> OperationalAlert:
    global _alert_counter
    _alert_counter += 1
    return OperationalAlert(
        alert_id=f"alert_{_alert_counter:04d}",
        severity=severity,
        category=category,
        message=message,
        metric_name=metric,
        value=value,
        threshold=threshold,
        recommended_action=action,
    )


# ── Health scoring ────────────────────────────────────────────────────────────

def _health_label(score: float) -> str:
    if score >= 0.80:
        return "healthy"
    if score >= 0.55:
        return "degraded"
    if score > 0.20:
        return "critical"
    return "down"


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    sorted_v = sorted(values)
    idx = int(math.ceil(pct / 100.0 * len(sorted_v))) - 1
    return sorted_v[max(0, idx)]


# ── Public API ────────────────────────────────────────────────────────────────

def assess(
    task_records: List[Dict[str, Any]],
    queue_snapshot: Optional[Dict[str, Any]] = None,
    api_load: Optional[Dict[str, float]] = None,
) -> OperationalHealth:
    """
    Compute operational health from raw execution records.
    Returns OperationalHealth (pure, no DB writes).

    Args:
        task_records: list of task dicts with keys:
                      execution_ms, status, retry_count
        queue_snapshot: {pending_count, total_capacity, ...}
        api_load: {provider: utilization_fraction}
    """
    alerts: List[OperationalAlert] = []
    bottlenecks: List[str] = []
    drift_details: List[str] = []

    n = len(task_records)
    latencies  = [t.get("execution_ms") or 0 for t in task_records if t.get("execution_ms")]
    failed     = [t for t in task_records if t.get("status") == "failed"]
    retried    = [t for t in task_records if (t.get("retry_count") or 0) > 0]

    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
    p95_latency = _percentile(latencies, 95)
    failure_rate = len(failed) / n if n > 0 else 0.0
    retry_rate   = len(retried) / n if n > 0 else 0.0
    # Throughput: assume records span 1 minute window for simplicity
    throughput = n / 1.0  # tasks per reporting window

    # Queue metrics
    q = queue_snapshot or {}
    queue_depth_pct = q.get("depth_pct", 0.0)

    # API pressure: max provider utilization
    api_util = max(api_load.values()) if api_load else 0.0

    # ── Latency alerts
    if avg_latency > _LATENCY_CRIT_MS:
        alerts.append(_alert(
            AlertSeverity.CRITICAL, "latency",
            f"Average task latency is critical: {avg_latency:.0f}ms (>{_LATENCY_CRIT_MS}ms).",
            "avg_task_latency_ms", avg_latency, _LATENCY_CRIT_MS,
            "Reduce concurrent workers or reduce task payload size.",
        ))
        bottlenecks.append("task_latency")
    elif avg_latency > _LATENCY_WARN_MS:
        alerts.append(_alert(
            AlertSeverity.WARNING, "latency",
            f"Task latency elevated: {avg_latency:.0f}ms (>{_LATENCY_WARN_MS}ms).",
            "avg_task_latency_ms", avg_latency, _LATENCY_WARN_MS,
            "Monitor trend; consider scaling concurrency limit.",
        ))

    # ── Failure rate alerts
    if failure_rate > _FAILURE_RATE_CRIT:
        alerts.append(_alert(
            AlertSeverity.CRITICAL, "failure_rate",
            f"Task failure rate critical: {failure_rate:.0%} (>{_FAILURE_RATE_CRIT:.0%}).",
            "failure_rate", failure_rate, _FAILURE_RATE_CRIT,
            "Run recovery engine. Inspect failed task errors immediately.",
        ))
        bottlenecks.append("task_failures")
    elif failure_rate > _FAILURE_RATE_WARN:
        alerts.append(_alert(
            AlertSeverity.WARNING, "failure_rate",
            f"Task failure rate elevated: {failure_rate:.0%}.",
            "failure_rate", failure_rate, _FAILURE_RATE_WARN,
            "Review failed task logs. Check provider API health.",
        ))

    # ── Retry rate alerts
    if retry_rate > _RETRY_RATE_WARN:
        alerts.append(_alert(
            AlertSeverity.WARNING, "retry",
            f"High retry rate: {retry_rate:.0%} of tasks retried.",
            "retry_rate", retry_rate, _RETRY_RATE_WARN,
            "Investigate root cause of transient failures.",
        ))

    # ── Queue depth alerts
    if queue_depth_pct > _QUEUE_DEPTH_CRIT:
        alerts.append(_alert(
            AlertSeverity.CRITICAL, "queue",
            f"Queue critically full: {queue_depth_pct:.0%} (>{_QUEUE_DEPTH_CRIT:.0%}).",
            "queue_depth_pct", queue_depth_pct, _QUEUE_DEPTH_CRIT,
            "Apply backpressure. Reject new low-priority tasks. Drain queue.",
        ))
        bottlenecks.append("queue_depth")
    elif queue_depth_pct > _QUEUE_DEPTH_WARN:
        alerts.append(_alert(
            AlertSeverity.WARNING, "queue",
            f"Queue filling up: {queue_depth_pct:.0%}.",
            "queue_depth_pct", queue_depth_pct, _QUEUE_DEPTH_WARN,
            "Monitor queue growth. Consider pausing low-priority intake.",
        ))

    # ── API pressure alerts
    if api_util > _API_PRESSURE_CRIT:
        alerts.append(_alert(
            AlertSeverity.CRITICAL, "api_pressure",
            f"API provider utilization critical: {api_util:.0%}.",
            "api_pressure", api_util, _API_PRESSURE_CRIT,
            "Throttle requests. Activate reserve capacity. Contact provider.",
        ))
        bottlenecks.append("api_pressure")
    elif api_util > _API_PRESSURE_WARN:
        alerts.append(_alert(
            AlertSeverity.WARNING, "api_pressure",
            f"API provider utilization elevated: {api_util:.0%}.",
            "api_pressure", api_util, _API_PRESSURE_WARN,
            "Spread requests across providers. Reduce parallel calls.",
        ))

    # ── Drift detection: compare first vs last half latency
    if len(latencies) >= 10:
        mid = len(latencies) // 2
        first_half_avg = sum(latencies[:mid]) / mid
        second_half_avg = sum(latencies[mid:]) / (len(latencies) - mid)
        if first_half_avg > 0 and (second_half_avg / first_half_avg) > 1.40:
            drift_details.append(
                f"Latency drift: recent avg {second_half_avg:.0f}ms vs "
                f"earlier {first_half_avg:.0f}ms (+{((second_half_avg/first_half_avg)-1):.0%})."
            )

    drift_detected = bool(drift_details)

    # ── Health score (penalty-based)
    score = 1.0
    score -= failure_rate * 0.40
    score -= min(retry_rate, 0.30) * 0.20
    score -= max(0.0, queue_depth_pct - 0.50) * 0.30
    score -= max(0.0, api_util - 0.70) * 0.20
    if avg_latency > _LATENCY_CRIT_MS:
        score -= 0.30
    elif avg_latency > _LATENCY_WARN_MS:
        score -= 0.10
    score = max(0.0, min(1.0, score))
    label = _health_label(score)

    metrics = HealthMetrics(
        avg_task_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        task_throughput_rpm=throughput,
        failure_rate=failure_rate,
        retry_rate=retry_rate,
        queue_depth_pct=queue_depth_pct,
        api_pressure=api_util,
        total_tasks=n,
        failed_tasks=len(failed),
        retried_tasks=len(retried),
    )

    crit_count = sum(1 for a in alerts if a.severity == AlertSeverity.CRITICAL)
    warn_count = sum(1 for a in alerts if a.severity == AlertSeverity.WARNING)

    return OperationalHealth(
        health_score=score,
        health_label=label,
        alerts=alerts,
        metrics=metrics,
        drift_detected=drift_detected,
        drift_details=drift_details,
        bottlenecks=bottlenecks,
        explanation=(
            f"Operational health: {label} ({score:.0%}). "
            f"{crit_count} critical, {warn_count} warning alerts. "
            f"Failure rate: {failure_rate:.0%}. "
            f"Avg latency: {avg_latency:.0f}ms. "
            + ("Drift detected." if drift_detected else "No drift.")
        ),
    )
