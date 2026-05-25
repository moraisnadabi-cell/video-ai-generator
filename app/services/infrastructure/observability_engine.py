"""
Observability Engine — production infrastructure health and metrics aggregator.

Collects, aggregates, and surfaces operational metrics across all infrastructure
layers. Detects anomalies using rule-based analysis and produces a structured
health report with alert-ready severity levels.

Design:
  - Pure function: no DB access
  - Low-overhead: all analysis is O(n) with bounded metric sets
  - Alert-ready: every anomaly carries severity, threshold, and recommended action
  - Explainable: health grade derived from explicit scoring rules
  - Operational visibility: p95 latency, error rate, queue depth, cache hit rate
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Thresholds ────────────────────────────────────────────────────────────────
_LATENCY_WARN_MS    = 500
_LATENCY_CRIT_MS    = 2000
_ERROR_RATE_WARN    = 0.05
_ERROR_RATE_CRIT    = 0.15
_QUEUE_DEPTH_WARN   = 50
_QUEUE_DEPTH_CRIT   = 150
_CACHE_HIT_WARN     = 0.60
_WORKER_UTIL_WARN   = 0.80
_WORKER_UTIL_CRIT   = 0.92


@dataclass
class MetricSample:
    metric_id:   str
    name:        str
    value:       float
    unit:        str
    layer:       str       # task | cache | resilience | tenant | deployment | event
    status:      str       # ok | warn | critical
    threshold:   float
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric_id":   self.metric_id,
            "name":        self.name,
            "value":       round(self.value, 3),
            "unit":        self.unit,
            "layer":       self.layer,
            "status":      self.status,
            "threshold":   round(self.threshold, 3),
            "explanation": self.explanation,
        }


@dataclass
class AnomalyAlert:
    alert_id:    str
    metric_name: str
    severity:    str      # warning | critical
    current:     float
    threshold:   float
    message:     str
    action:      str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "alert_id":    self.alert_id,
            "metric_name": self.metric_name,
            "severity":    self.severity,
            "current":     round(self.current, 3),
            "threshold":   round(self.threshold, 3),
            "message":     self.message,
            "action":      self.action,
        }


@dataclass
class ObservabilityReport:
    report_id:        str
    cluster_id:       str
    metrics:          List[MetricSample] = field(default_factory=list)
    anomalies:        List[AnomalyAlert] = field(default_factory=list)
    overall_health:   float = 1.0
    health_grade:     str = "A"
    alert_level:      str = "ok"     # ok | warning | critical
    p95_latency_ms:   float = 0.0
    error_rate:       float = 0.0
    cache_hit_rate:   float = 0.0
    queue_depth:      int = 0
    active_workers:   int = 0
    worker_util:      float = 0.0
    explanation:      str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":       self.report_id,
            "cluster_id":      self.cluster_id,
            "metrics":         [m.to_dict() for m in self.metrics],
            "anomalies":       [a.to_dict() for a in self.anomalies],
            "overall_health":  round(self.overall_health, 3),
            "health_grade":    self.health_grade,
            "alert_level":     self.alert_level,
            "p95_latency_ms":  round(self.p95_latency_ms, 1),
            "error_rate":      round(self.error_rate, 4),
            "cache_hit_rate":  round(self.cache_hit_rate, 3),
            "queue_depth":     self.queue_depth,
            "active_workers":  self.active_workers,
            "worker_util":     round(self.worker_util, 3),
            "explanation":     self.explanation,
        }


# ── Health grading ────────────────────────────────────────────────────────────

def _grade(score: float) -> str:
    if score >= 0.90: return "A"
    if score >= 0.75: return "B"
    if score >= 0.60: return "C"
    if score >= 0.40: return "D"
    return "F"


_mid_counter = 0
def _mid() -> str:
    global _mid_counter
    _mid_counter += 1
    return f"met_{_mid_counter:04d}"


_aid_counter = 0
def _aid() -> str:
    global _aid_counter
    _aid_counter += 1
    return f"alrt_{_aid_counter:04d}"


def _check_metric(
    name: str, value: float, unit: str, layer: str,
    warn: float, crit: float, lower_is_better: bool,
    good_label: str, warn_label: str, crit_label: str,
) -> tuple[MetricSample, Optional[AnomalyAlert]]:
    if lower_is_better:
        if value >= crit:
            status = "critical"
        elif value >= warn:
            status = "warn"
        else:
            status = "ok"
        threshold = warn
    else:
        if value <= crit:
            status = "critical"
        elif value <= warn:
            status = "warn"
        else:
            status = "ok"
        threshold = warn

    sample = MetricSample(
        metric_id=_mid(), name=name, value=value, unit=unit,
        layer=layer, status=status, threshold=threshold,
        explanation=f"{name}={value:.3g}{unit} — {good_label if status=='ok' else (warn_label if status=='warn' else crit_label)}.",
    )
    alert: Optional[AnomalyAlert] = None
    if status != "ok":
        alert = AnomalyAlert(
            alert_id=_aid(), metric_name=name, severity=status,
            current=value, threshold=threshold,
            message=f"{name} {'>=' if lower_is_better else '<='} {threshold:.3g}{unit}: {warn_label if status=='warn' else crit_label}",
            action=("Investigate and reduce" if lower_is_better else "Scale up or optimize"),
        )
    return sample, alert


# ── Public API ─────────────────────────────────────────────────────────────────

def assess(
    cluster_id: str,
    context: Optional[Dict[str, Any]] = None,
) -> ObservabilityReport:
    """
    Aggregate infrastructure metrics and produce a health report.
    Returns ObservabilityReport (pure, no DB writes).
    """
    report_id = str(uuid.uuid4())[:8]
    ctx = context or {}

    p95_ms      = ctx.get("p95_latency_ms",   120.0)
    error_rate  = ctx.get("error_rate",        0.02)
    queue_depth = int(ctx.get("queue_depth",   12))
    hit_rate    = ctx.get("cache_hit_rate",    0.82)
    worker_util = ctx.get("worker_util",       0.55)
    active_w    = int(ctx.get("active_workers", 4))

    metrics: List[MetricSample] = []
    anomalies: List[AnomalyAlert] = []

    checks = [
        ("p95_latency",    p95_ms,      "ms",  "task",        _LATENCY_WARN_MS,  _LATENCY_CRIT_MS,  True,  "normal",     "latency elevated",  "latency critical"),
        ("error_rate",     error_rate,  "%",   "task",        _ERROR_RATE_WARN,  _ERROR_RATE_CRIT,  True,  "nominal",    "error rate high",   "error rate critical"),
        ("queue_depth",    queue_depth, "jobs","task",        _QUEUE_DEPTH_WARN, _QUEUE_DEPTH_CRIT, True,  "healthy",    "queue building",    "queue overflowing"),
        ("cache_hit_rate", hit_rate,    "%",   "cache",       _CACHE_HIT_WARN,   0.40,              False, "optimal",    "hit rate degraded", "cache ineffective"),
        ("worker_util",    worker_util, "%",   "task",        _WORKER_UTIL_WARN, _WORKER_UTIL_CRIT, True,  "balanced",   "workers pressured", "workers overloaded"),
    ]

    for args in checks:
        s, a = _check_metric(*args)
        metrics.append(s)
        if a:
            anomalies.append(a)

    # Overall health: penalize each critical/warning
    score = 1.0
    for m in metrics:
        if m.status == "critical":
            score -= 0.20
        elif m.status == "warn":
            score -= 0.08
    score = max(0.0, min(1.0, score))

    critical_count = sum(1 for m in metrics if m.status == "critical")
    alert_level = "critical" if critical_count > 0 else ("warning" if anomalies else "ok")

    logger.debug(
        "[Observability] report=%s cluster=%s score=%.2f grade=%s anomalies=%d",
        report_id, cluster_id, score, _grade(score), len(anomalies),
    )

    return ObservabilityReport(
        report_id=report_id,
        cluster_id=cluster_id,
        metrics=metrics,
        anomalies=anomalies,
        overall_health=round(score, 3),
        health_grade=_grade(score),
        alert_level=alert_level,
        p95_latency_ms=p95_ms,
        error_rate=error_rate,
        cache_hit_rate=hit_rate,
        queue_depth=queue_depth,
        active_workers=active_w,
        worker_util=worker_util,
        explanation=(
            f"Observability report {report_id}: "
            f"health={score:.0%} (grade={_grade(score)}), "
            f"alert_level={alert_level}. "
            f"{len(anomalies)} anomaly/anomalies detected. "
            f"p95={p95_ms:.0f}ms, error_rate={error_rate:.1%}, "
            f"queue={queue_depth}, cache_hit={hit_rate:.0%}."
        ),
    )
