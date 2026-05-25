"""
Infrastructure Resilience Engine — circuit-breaker and cascading failure protection.

Monitors subsystem health, opens circuit breakers on failure patterns, coordinates
failover logic, and produces explainable resilience actions to protect orchestration
continuity against degradation and cascading failures.

Design:
  - Pure function: assess() has no DB access
  - Circuit-breaker: per-subsystem states (closed | open | half-open)
  - Cascade protection: opening one circuit prevents chain reactions (Part 11)
  - Replay-safe: all actions include rollback_info
  - Explainable: every action includes trigger reason and recovery plan
  - Anti-cascade (Part 11): max circuits open simultaneously capped
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants (Part 11) ────────────────────────────────────────────────
_CIRCUIT_OPEN_ERROR_RATE    = 0.10   # open circuit when error rate exceeds this
_CIRCUIT_OPEN_LATENCY_MS    = 1500   # open circuit when p95 latency exceeds this
_HALF_OPEN_RECOVERY_RATE    = 0.03   # half-open when error rate drops below this
_MAX_OPEN_CIRCUITS          = 3      # anti-cascade: never open more than this
_MIN_RESILIENCE_SCORE       = 0.30   # below this → declare infrastructure critical

# ── Default subsystem registry ────────────────────────────────────────────────
_DEFAULT_SUBSYSTEMS = [
    "task_orchestrator",
    "event_stream",
    "cache_layer",
    "tenant_isolation",
    "observability",
    "deployment_orchestrator",
]


@dataclass
class CircuitBreakerState:
    subsystem:    str
    state:        str        # closed | open | half-open
    error_rate:   float
    p95_latency:  float
    failure_count: int
    trip_reason:  str
    recovery_hint: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "subsystem":    self.subsystem,
            "state":        self.state,
            "error_rate":   round(self.error_rate, 4),
            "p95_latency":  round(self.p95_latency, 1),
            "failure_count": self.failure_count,
            "trip_reason":  self.trip_reason,
            "recovery_hint": self.recovery_hint,
        }


@dataclass
class ResilienceAction:
    action_id:     str
    action_type:   str      # open_circuit | half_open | close_circuit | failover | degrade | drain
    subsystem:     str
    trigger_reason: str
    recovery_plan:  str
    cascade_risk:   str     # low | medium | high
    applied:        bool
    rollback_info:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_id":     self.action_id,
            "action_type":   self.action_type,
            "subsystem":     self.subsystem,
            "trigger_reason": self.trigger_reason,
            "recovery_plan":  self.recovery_plan,
            "cascade_risk":   self.cascade_risk,
            "applied":        self.applied,
            "rollback_info":  self.rollback_info,
        }


@dataclass
class ResilienceReport:
    report_id:             str
    cluster_id:            str
    circuit_breakers:      List[CircuitBreakerState] = field(default_factory=list)
    actions:               List[ResilienceAction] = field(default_factory=list)
    protected_subsystems:  List[str] = field(default_factory=list)
    degraded_subsystems:   List[str] = field(default_factory=list)
    failed_subsystems:     List[str] = field(default_factory=list)
    open_circuits:         List[str] = field(default_factory=list)
    half_open_circuits:    List[str] = field(default_factory=list)
    overall_resilience:    float = 1.0
    cascade_risk:          str = "low"
    infrastructure_stable: bool = True
    explanation:           str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":             self.report_id,
            "cluster_id":            self.cluster_id,
            "circuit_breakers":      [c.to_dict() for c in self.circuit_breakers],
            "actions":               [a.to_dict() for a in self.actions],
            "protected_subsystems":  self.protected_subsystems,
            "degraded_subsystems":   self.degraded_subsystems,
            "failed_subsystems":     self.failed_subsystems,
            "open_circuits":         self.open_circuits,
            "half_open_circuits":    self.half_open_circuits,
            "overall_resilience":    round(self.overall_resilience, 3),
            "cascade_risk":          self.cascade_risk,
            "infrastructure_stable": self.infrastructure_stable,
            "explanation":           self.explanation,
        }


# ── Circuit analysis ──────────────────────────────────────────────────────────

_act_counter = 0
def _acid() -> str:
    global _act_counter
    _act_counter += 1
    return f"ra_{_act_counter:04d}"


def _analyze_subsystem(
    name: str,
    error_rate: float,
    p95_ms: float,
    failure_count: int,
    open_count: int,
) -> tuple[CircuitBreakerState, Optional[ResilienceAction]]:
    # Determine circuit state
    if error_rate >= _CIRCUIT_OPEN_ERROR_RATE or p95_ms >= _CIRCUIT_OPEN_LATENCY_MS:
        if failure_count > 5:
            state = "open"
            trip  = f"error_rate={error_rate:.0%} >= {_CIRCUIT_OPEN_ERROR_RATE:.0%} OR latency={p95_ms:.0f}ms >= {_CIRCUIT_OPEN_LATENCY_MS:.0f}ms"
            recovery = f"Retry {name} after 30s backoff. If error_rate < {_HALF_OPEN_RECOVERY_RATE:.0%}, transition to half-open."
        else:
            state = "half-open"
            trip  = f"Degraded: error_rate={error_rate:.0%}, monitoring."
            recovery = "Allow limited traffic probe requests through."
    elif error_rate <= _HALF_OPEN_RECOVERY_RATE and p95_ms < _CIRCUIT_OPEN_LATENCY_MS * 0.5:
        state = "closed"
        trip  = ""
        recovery = "Subsystem healthy."
    else:
        state = "closed"
        trip  = ""
        recovery = "Nominal."

    cb = CircuitBreakerState(
        subsystem=name, state=state,
        error_rate=error_rate, p95_latency=p95_ms,
        failure_count=failure_count,
        trip_reason=trip, recovery_hint=recovery,
    )

    action: Optional[ResilienceAction] = None
    if state == "open" and open_count < _MAX_OPEN_CIRCUITS:
        action = ResilienceAction(
            action_id=_acid(),
            action_type="open_circuit",
            subsystem=name,
            trigger_reason=trip,
            recovery_plan=recovery,
            cascade_risk="medium" if open_count >= 2 else "low",
            applied=True,
            rollback_info=f"Close circuit for {name} once error_rate < {_HALF_OPEN_RECOVERY_RATE:.0%} for 60s.",
        )
    elif state == "half-open":
        action = ResilienceAction(
            action_id=_acid(),
            action_type="half_open",
            subsystem=name,
            trigger_reason=trip,
            recovery_plan=recovery,
            cascade_risk="low",
            applied=True,
            rollback_info=f"Re-open circuit if error spike detected during probe.",
        )

    return cb, action


# ── Public API ─────────────────────────────────────────────────────────────────

def assess(
    cluster_id: str,
    subsystems: Optional[List[str]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> ResilienceReport:
    """
    Assess infrastructure resilience across all subsystems.
    Returns ResilienceReport (pure, no DB writes).
    """
    report_id   = str(uuid.uuid4())[:8]
    ctx         = context or {}
    sub_list    = subsystems or _DEFAULT_SUBSYSTEMS

    cbs:     List[CircuitBreakerState] = []
    actions: List[ResilienceAction]    = []
    open_count = 0

    for sub in sub_list:
        error_rate    = ctx.get(f"error_rate_{sub}",  ctx.get("error_rate",   0.02))
        p95_ms        = ctx.get(f"p95_ms_{sub}",      ctx.get("p95_latency_ms", 120.0))
        failure_count = int(ctx.get(f"failures_{sub}", ctx.get("failure_count", 0)))

        cb, action = _analyze_subsystem(sub, error_rate, p95_ms, failure_count, open_count)
        cbs.append(cb)
        if action:
            actions.append(action)
        if cb.state == "open":
            open_count += 1

    open_circuits     = [c.subsystem for c in cbs if c.state == "open"]
    half_open         = [c.subsystem for c in cbs if c.state == "half-open"]
    degraded          = [c.subsystem for c in cbs if c.state != "closed"]
    failed            = [c.subsystem for c in cbs if c.state == "open"]
    protected         = [c.subsystem for c in cbs if c.state == "closed"]

    # Overall resilience: each open circuit subtracts 0.20, each half-open 0.08
    score = 1.0 - (len(open_circuits) * 0.20) - (len(half_open) * 0.08)
    score = max(0.0, min(1.0, score))

    cascade_risk = "high" if len(open_circuits) >= 3 else ("medium" if len(open_circuits) >= 2 else "low")
    stable       = score >= _MIN_RESILIENCE_SCORE and len(open_circuits) < _MAX_OPEN_CIRCUITS

    logger.debug(
        "[Resilience] report=%s cluster=%s open=%d half_open=%d score=%.2f",
        report_id, cluster_id, len(open_circuits), len(half_open), score,
    )

    return ResilienceReport(
        report_id=report_id,
        cluster_id=cluster_id,
        circuit_breakers=cbs,
        actions=actions,
        protected_subsystems=protected,
        degraded_subsystems=degraded,
        failed_subsystems=failed,
        open_circuits=open_circuits,
        half_open_circuits=half_open,
        overall_resilience=round(score, 3),
        cascade_risk=cascade_risk,
        infrastructure_stable=stable,
        explanation=(
            f"Resilience report {report_id}: score={score:.0%}, cascade_risk={cascade_risk}. "
            f"{len(open_circuits)} circuit(s) open, {len(half_open)} half-open. "
            f"{len(protected)}/{len(sub_list)} subsystems protected. "
            + ("Infrastructure STABLE." if stable else "Infrastructure UNSTABLE — intervention required.")
        ),
    )
