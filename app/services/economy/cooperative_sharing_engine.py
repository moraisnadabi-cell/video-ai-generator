"""
Cooperative Sharing Engine — Phase 16.
Identifies opportunities for agents to share underutilised resources
cooperatively, forms sharing agreements, and tracks shared pools.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_SHARE_IDLE_THRESHOLD = 0.35   # agent idle >35% can share surplus
_MIN_SHARE_QUANTITY   = 0.50   # minimum shareable unit


@dataclass
class SharingOpportunity:
    opp_id:        str
    donor:         str
    resource_type: str
    shareable_qty: float
    idle_pct:      float
    candidate_recipients: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "opp_id":         self.opp_id,
            "donor":          self.donor,
            "resource_type":  self.resource_type,
            "shareable_qty":  round(self.shareable_qty, 3),
            "idle_pct":       round(self.idle_pct, 3),
            "recipients":     self.candidate_recipients,
        }


@dataclass
class SharingAgreement:
    agreement_id:  str
    donor:         str
    recipient:     str
    resource_type: str
    shared_qty:    float
    duration_s:    float
    created_at:    float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agreement_id": self.agreement_id,
            "donor":        self.donor,
            "recipient":    self.recipient,
            "resource_type": self.resource_type,
            "shared_qty":   round(self.shared_qty, 3),
            "duration_s":   self.duration_s,
            "created_at":   self.created_at,
        }


@dataclass
class CooperativeShareResult:
    result_id:    str
    opportunities: List[SharingOpportunity]
    agreements:    List[SharingAgreement]
    total_shared:  float
    cooperation_score: float
    explanation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "result_id":         self.result_id,
            "opportunities":     [o.to_dict() for o in self.opportunities],
            "agreements":        [a.to_dict() for a in self.agreements],
            "total_shared":      round(self.total_shared, 3),
            "cooperation_score": round(self.cooperation_score, 3),
            "explanation":       self.explanation,
        }


def find_opportunities(
    agent_allocations: List[Dict[str, Any]],   # {agent_id, resource_type, allocated, consumed}
    needy_agents:      List[Dict[str, Any]],   # {agent_id, resource_type, deficit}
) -> CooperativeShareResult:
    opportunities: List[SharingOpportunity] = []
    agreements:    List[SharingAgreement]   = []
    total_shared = 0.0

    # Index needy agents by resource type
    needy_by_type: Dict[str, List[Dict[str, Any]]] = {}
    for n in needy_agents:
        rt = n.get("resource_type", "cpu")
        needy_by_type.setdefault(rt, []).append(n)

    for alloc in agent_allocations:
        agent_id = alloc.get("agent_id", "unknown")
        rt       = alloc.get("resource_type", "cpu")
        allocated = float(alloc.get("allocated", 0.0))
        consumed  = float(alloc.get("consumed", 0.0))

        if allocated <= 0:
            continue
        idle_pct = 1.0 - (consumed / allocated)
        if idle_pct < _SHARE_IDLE_THRESHOLD:
            continue

        shareable = (allocated - consumed) * 0.70   # share 70% of idle
        if shareable < _MIN_SHARE_QUANTITY:
            continue

        recipients = [n.get("agent_id") for n in needy_by_type.get(rt, [])]
        opp = SharingOpportunity(
            opp_id=f"opp_{uuid.uuid4().hex[:8]}",
            donor=agent_id,
            resource_type=rt,
            shareable_qty=shareable,
            idle_pct=idle_pct,
            candidate_recipients=recipients,
        )
        opportunities.append(opp)

        # Form agreements
        remaining = shareable
        for needy in needy_by_type.get(rt, []):
            if remaining <= 0:
                break
            deficit = float(needy.get("deficit", 0))
            give    = min(deficit, remaining)
            if give <= 0:
                continue
            remaining -= give
            total_shared += give
            agreements.append(SharingAgreement(
                agreement_id=f"agr_{uuid.uuid4().hex[:8]}",
                donor=agent_id,
                recipient=needy.get("agent_id", "unknown"),
                resource_type=rt,
                shared_qty=give,
                duration_s=300.0,
            ))
            logger.info("[Sharing] %s shares %.2f %s with %s",
                        agent_id, give, rt, needy.get("agent_id"))

    coop_score = min(1.0, total_shared / max(
        sum(float(a.get("allocated", 0)) for a in agent_allocations), 1.0
    ) * 5)

    notes = []
    if agreements:
        notes.append(f"{len(agreements)} sharing agreement(s) formed. Total: {total_shared:.1f} units.")
    elif opportunities:
        notes.append(f"{len(opportunities)} opportunity(ies) found but no needy recipients matched.")
    else:
        notes.append("No sharing opportunities detected — agents efficiently utilised.")

    return CooperativeShareResult(
        result_id=f"cse_{uuid.uuid4().hex[:10]}",
        opportunities=opportunities,
        agreements=agreements,
        total_shared=total_shared,
        cooperation_score=coop_score,
        explanation=" ".join(notes),
    )
