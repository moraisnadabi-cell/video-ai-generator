"""
Conflict Resolver — Phase 16.
Detects and resolves resource conflicts between competing agents
using three strategies: priority-based, fairness-based, and hybrid.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ResourceConflict:
    conflict_id:   str
    resource_type: str
    contested_qty: float
    claimants:     List[Dict[str, Any]]   # [{agent_id, requested, priority}]
    available:     float
    severity:      str   # low / medium / high / critical

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conflict_id":   self.conflict_id,
            "resource_type": self.resource_type,
            "contested_qty": round(self.contested_qty, 3),
            "available":     round(self.available, 3),
            "claimants":     self.claimants,
            "severity":      self.severity,
        }


@dataclass
class ConflictResolution:
    resolution_id: str
    conflict_id:   str
    strategy:      str   # priority / fairness / hybrid
    grants:        List[Dict[str, Any]]
    denied:        List[str]
    total_granted: float
    satisfaction:  float
    explanation:   str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "resolution_id": self.resolution_id,
            "conflict_id":   self.conflict_id,
            "strategy":      self.strategy,
            "grants":        self.grants,
            "denied":        self.denied,
            "total_granted": round(self.total_granted, 3),
            "satisfaction":  round(self.satisfaction, 3),
            "explanation":   self.explanation,
        }


@dataclass
class ResolutionReport:
    report_id:   str
    conflicts:   List[ResourceConflict]
    resolutions: List[ConflictResolution]
    total_conflicts: int
    resolved_count:  int
    unresolved:      List[str]
    explanation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":       self.report_id,
            "conflicts":       [c.to_dict() for c in self.conflicts],
            "resolutions":     [r.to_dict() for r in self.resolutions],
            "total_conflicts": self.total_conflicts,
            "resolved_count":  self.resolved_count,
            "unresolved":      self.unresolved,
            "explanation":     self.explanation,
        }


def _detect_conflicts(
    requests:          List[Dict[str, Any]],
    available_by_type: Dict[str, float],
) -> List[ResourceConflict]:
    by_type: Dict[str, List[Dict[str, Any]]] = {}
    for r in requests:
        rt = r.get("resource_type", "cpu")
        by_type.setdefault(rt, []).append(r)

    conflicts = []
    for rt, reqs in by_type.items():
        total_req = sum(float(r.get("quantity", 0)) for r in reqs)
        avail     = float(available_by_type.get(rt, 0))
        if total_req > avail and len(reqs) > 1:
            over = total_req - avail
            severity = (
                "critical" if over / avail > 1.0 else
                "high"     if over / avail > 0.50 else
                "medium"   if over / avail > 0.20 else "low"
            )
            conflicts.append(ResourceConflict(
                conflict_id=f"cnf_{uuid.uuid4().hex[:8]}",
                resource_type=rt,
                contested_qty=total_req,
                claimants=[{"agent_id": r.get("agent_id"), "requested": r.get("quantity"),
                             "priority": r.get("priority", 0.5)} for r in reqs],
                available=avail,
                severity=severity,
            ))
    return conflicts


def _resolve_priority(conflict: ResourceConflict) -> ConflictResolution:
    avail = conflict.available
    sorted_c = sorted(conflict.claimants, key=lambda x: -float(x.get("priority", 0.5)))
    grants = []
    denied = []
    total_granted = 0.0
    for c in sorted_c:
        want = float(c.get("requested", 0))
        give = min(want, avail)
        avail -= give
        total_granted += give
        grants.append({"agent_id": c["agent_id"], "granted": round(give, 3),
                        "requested": round(want, 3)})
        if give < want * 0.5:
            denied.append(c["agent_id"])
    total_req  = sum(float(c.get("requested", 0)) for c in conflict.claimants)
    satisfaction = total_granted / total_req if total_req > 0 else 0.0
    return ConflictResolution(
        resolution_id=f"res_{uuid.uuid4().hex[:8]}",
        conflict_id=conflict.conflict_id,
        strategy="priority",
        grants=grants, denied=denied,
        total_granted=total_granted,
        satisfaction=satisfaction,
        explanation=f"Priority resolution: top {len(grants)-len(denied)} agents served first.",
    )


def _resolve_fairness(conflict: ResourceConflict) -> ConflictResolution:
    n     = len(conflict.claimants)
    share = conflict.available / max(n, 1)
    grants = []
    denied = []
    total_granted = 0.0
    for c in conflict.claimants:
        want  = float(c.get("requested", 0))
        give  = min(want, share)
        total_granted += give
        grants.append({"agent_id": c["agent_id"], "granted": round(give, 3),
                        "requested": round(want, 3)})
        if give < want * 0.5:
            denied.append(c["agent_id"])
    total_req = sum(float(c.get("requested", 0)) for c in conflict.claimants)
    return ConflictResolution(
        resolution_id=f"res_{uuid.uuid4().hex[:8]}",
        conflict_id=conflict.conflict_id,
        strategy="fairness",
        grants=grants, denied=denied,
        total_granted=total_granted,
        satisfaction=total_granted / total_req if total_req > 0 else 0.0,
        explanation=f"Fairness resolution: {share:.2f} units equally shared across {n} agents.",
    )


def _resolve_hybrid(conflict: ResourceConflict) -> ConflictResolution:
    # 60% by priority, 40% equal
    n     = len(conflict.claimants)
    pool_pri  = conflict.available * 0.60
    pool_fair = conflict.available * 0.40
    fair_share = pool_fair / max(n, 1)

    sorted_c = sorted(conflict.claimants, key=lambda x: -float(x.get("priority", 0.5)))
    grants = []
    denied = []
    total_granted = 0.0
    for c in sorted_c:
        want  = float(c.get("requested", 0))
        pri_give  = min(want * 0.60, pool_pri)
        fair_give = min(want * 0.40, fair_share)
        give  = pri_give + fair_give
        pool_pri -= pri_give
        total_granted += give
        grants.append({"agent_id": c["agent_id"], "granted": round(give, 3),
                        "requested": round(want, 3)})
        if give < want * 0.5:
            denied.append(c["agent_id"])
    total_req = sum(float(c.get("requested", 0)) for c in conflict.claimants)
    return ConflictResolution(
        resolution_id=f"res_{uuid.uuid4().hex[:8]}",
        conflict_id=conflict.conflict_id,
        strategy="hybrid",
        grants=grants, denied=denied,
        total_granted=total_granted,
        satisfaction=total_granted / total_req if total_req > 0 else 0.0,
        explanation="Hybrid: 60% priority-weighted + 40% equal share.",
    )


def resolve(
    requests:          List[Dict[str, Any]],
    available_by_type: Dict[str, float],
    strategy:          str = "hybrid",
    context:           Optional[Dict[str, Any]] = None,
) -> ResolutionReport:
    conflicts   = _detect_conflicts(requests, available_by_type)
    resolutions: List[ConflictResolution] = []
    unresolved: List[str] = []

    for conflict in conflicts:
        try:
            if strategy == "priority":
                res = _resolve_priority(conflict)
            elif strategy == "fairness":
                res = _resolve_fairness(conflict)
            else:
                res = _resolve_hybrid(conflict)
            resolutions.append(res)
        except Exception as e:
            logger.error("[ConflictResolver] resolution failed: %s", e)
            unresolved.append(conflict.conflict_id)

    notes = [f"{len(conflicts)} conflict(s) detected."]
    if resolutions:
        notes.append(f"{len(resolutions)} resolved via {strategy} strategy.")
    if unresolved:
        notes.append(f"{len(unresolved)} unresolved.")

    return ResolutionReport(
        report_id=f"rpt_{uuid.uuid4().hex[:10]}",
        conflicts=conflicts,
        resolutions=resolutions,
        total_conflicts=len(conflicts),
        resolved_count=len(resolutions),
        unresolved=unresolved,
        explanation=" ".join(notes),
    )
