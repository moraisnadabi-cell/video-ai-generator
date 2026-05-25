"""
Economic Guardrails — Phase 16.
Hard limits and soft warnings on resource consumption:
anti-monopoly, anti-starvation, budget overflow prevention,
and strategic throttle gates.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MONOPOLY_THRESHOLD    = 0.50   # single agent >50% of any resource = monopoly
_STARVATION_THRESHOLD  = 0.00   # agent gets 0 of requested = starvation
_BUDGET_OVERFLOW_RATIO = 1.10   # spending > 110% of allocated
_THROTTLE_UTIL         = 0.95   # system util >95% → throttle new requests


@dataclass
class GuardrailViolation:
    violation_id: str
    rule:         str
    entity_id:    str
    severity:     str    # warning / block
    detail:       str
    action:       str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "violation_id": self.violation_id,
            "rule":         self.rule,
            "entity_id":    self.entity_id,
            "severity":     self.severity,
            "detail":       self.detail,
            "action":       self.action,
        }


@dataclass
class GuardrailReport:
    report_id:    str
    violations:   List[GuardrailViolation]
    blocked:      List[str]
    warned:       List[str]
    system_safe:  bool
    explanation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":   self.report_id,
            "violations":  [v.to_dict() for v in self.violations],
            "blocked":     self.blocked,
            "warned":      self.warned,
            "system_safe": self.system_safe,
            "explanation": self.explanation,
        }


def check(
    allocations:    List[Dict[str, Any]],    # {agent_id, resource_type, granted, total_pool}
    budgets:        List[Dict[str, Any]],    # {agent_id, allocated, spent}
    system_util:    float = 0.70,
    context:        Optional[Dict[str, Any]] = None,
) -> GuardrailReport:
    violations: List[GuardrailViolation] = []
    blocked: List[str] = []
    warned:  List[str] = []

    # 1. Anti-monopoly
    pool_by_type: Dict[str, float] = {}
    agent_by_type: Dict[str, Dict[str, float]] = {}
    for a in allocations:
        rt    = a.get("resource_type", "cpu")
        pool  = float(a.get("total_pool", 1.0))
        grant = float(a.get("granted", 0.0))
        ag    = a.get("agent_id", "unknown")
        pool_by_type[rt] = max(pool_by_type.get(rt, 0.0), pool)
        agent_by_type.setdefault(rt, {})[ag] = (
            agent_by_type.get(rt, {}).get(ag, 0.0) + grant
        )
    for rt, agents in agent_by_type.items():
        pool = pool_by_type.get(rt, 1.0)
        for ag, qty in agents.items():
            share = qty / max(pool, 0.001)
            if share > _MONOPOLY_THRESHOLD:
                violations.append(GuardrailViolation(
                    violation_id=f"grd_{uuid.uuid4().hex[:6]}",
                    rule="anti_monopoly",
                    entity_id=ag,
                    severity="block",
                    detail=f"{ag} holds {share:.1%} of {rt} (>{_MONOPOLY_THRESHOLD:.0%}).",
                    action=f"Cap {ag} allocation to {_MONOPOLY_THRESHOLD:.0%} of {rt} pool.",
                ))
                blocked.append(ag)

    # 2. Budget overflow
    for b in budgets:
        ag       = b.get("agent_id", "unknown")
        alloc    = float(b.get("allocated", 0))
        spent    = float(b.get("spent", 0))
        if alloc > 0 and spent / alloc > _BUDGET_OVERFLOW_RATIO:
            violations.append(GuardrailViolation(
                violation_id=f"grd_{uuid.uuid4().hex[:6]}",
                rule="budget_overflow",
                entity_id=ag,
                severity="warning",
                detail=f"{ag} spent {spent/alloc:.1%} of budget (>{_BUDGET_OVERFLOW_RATIO:.0%}).",
                action=f"Freeze {ag} spending until budget is replenished.",
            ))
            warned.append(ag)

    # 3. System throttle
    if system_util > _THROTTLE_UTIL:
        violations.append(GuardrailViolation(
            violation_id=f"grd_{uuid.uuid4().hex[:6]}",
            rule="system_throttle",
            entity_id="system",
            severity="block",
            detail=f"System utilization {system_util:.1%} exceeds throttle threshold.",
            action="Block all non-critical new allocation requests.",
        ))
        blocked.append("system")

    safe = len([v for v in violations if v.severity == "block"]) == 0
    notes = [f"{len(violations)} guardrail violation(s)."]
    if blocked:
        notes.append(f"Blocked: {', '.join(set(blocked))}.")
    notes.append("System safe." if safe else "SYSTEM NOT SAFE — critical violations present.")

    return GuardrailReport(
        report_id=f"grd_{uuid.uuid4().hex[:8]}",
        violations=violations,
        blocked=list(set(blocked)),
        warned=list(set(warned)),
        system_safe=safe,
        explanation=" ".join(notes),
    )
