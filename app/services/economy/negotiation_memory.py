"""
Negotiation Memory — Phase 16.
Stores negotiation history, recognizes patterns, and supplies
priors to improve future negotiation outcomes.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MAX_RECORDS    = 1000
_PATTERN_WINDOW = 20    # last N records for pattern detection


@dataclass
class NegotiationMemoryRecord:
    negotiation_id: str
    parties:        List[str]
    resource_type:  str
    requested:      float
    agreed:         Optional[float]
    outcome:        str             # success / failed / timeout / cancelled
    rounds:         int
    duration_ms:    float
    protocol:       str
    ts:             float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "negotiation_id": self.negotiation_id,
            "parties":        self.parties,
            "resource_type":  self.resource_type,
            "requested":      round(self.requested, 3),
            "agreed":         round(self.agreed, 3) if self.agreed is not None else None,
            "outcome":        self.outcome,
            "rounds":         self.rounds,
            "duration_ms":    round(self.duration_ms, 1),
            "protocol":       self.protocol,
            "ts":             self.ts,
        }


@dataclass
class NegotiationPattern:
    resource_type:   str
    success_rate:    float
    avg_rounds:      float
    avg_agreement:   float    # as % of requested
    common_protocol: str
    insight:         str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "resource_type":  self.resource_type,
            "success_rate":   round(self.success_rate, 3),
            "avg_rounds":     round(self.avg_rounds, 2),
            "avg_agreement":  round(self.avg_agreement, 3),
            "common_protocol": self.common_protocol,
            "insight":        self.insight,
        }


class NegotiationMemoryStore:
    def __init__(self) -> None:
        self._records: List[NegotiationMemoryRecord] = []
        self._lock = asyncio.Lock()

    async def record(self, rec: NegotiationMemoryRecord) -> None:
        async with self._lock:
            self._records.append(rec)
            if len(self._records) > _MAX_RECORDS:
                self._records = self._records[-_MAX_RECORDS:]

    def patterns(self, resource_type: Optional[str] = None) -> List[NegotiationPattern]:
        window = self._records[-_PATTERN_WINDOW:]
        if resource_type:
            window = [r for r in window if r.resource_type == resource_type]

        rtypes = {r.resource_type for r in window}
        patterns: List[NegotiationPattern] = []
        for rt in sorted(rtypes):
            recs = [r for r in window if r.resource_type == rt]
            succ = [r for r in recs if r.outcome == "success"]
            sr   = len(succ) / max(len(recs), 1)
            avg_rounds = sum(r.rounds for r in recs) / max(len(recs), 1)
            avg_agree  = (sum((r.agreed / r.requested) for r in succ if r.requested > 0)
                          / max(len(succ), 1))
            protocols  = [r.protocol for r in recs]
            common     = max(set(protocols), key=protocols.count) if protocols else "sealed_bid"

            if sr >= 0.80:
                insight = f"{rt} negotiations converge quickly. Use {common} protocol."
            elif sr >= 0.50:
                insight = f"{rt} negotiations moderately successful. Increase concessions."
            else:
                insight = f"{rt} negotiations frequently fail. Revisit reserve prices."

            patterns.append(NegotiationPattern(
                resource_type=rt, success_rate=sr, avg_rounds=avg_rounds,
                avg_agreement=avg_agree, common_protocol=common, insight=insight,
            ))
        return patterns

    def prior_for(self, agent_id: str, resource_type: str) -> Dict[str, Any]:
        relevant = [r for r in self._records
                    if agent_id in r.parties and r.resource_type == resource_type][-10:]
        if not relevant:
            return {"success_rate": 0.5, "avg_agreement": 0.75, "suggested_protocol": "sealed_bid"}
        succ = [r for r in relevant if r.outcome == "success"]
        return {
            "success_rate":       len(succ) / len(relevant),
            "avg_agreement":      sum((r.agreed / r.requested) for r in succ
                                      if r.requested > 0) / max(len(succ), 1),
            "suggested_protocol": max(
                {r.protocol for r in succ}, key=list(r.protocol for r in succ).count
            ) if succ else "sealed_bid",
        }

    def recent(self, limit: int = 20) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self._records[-limit:]]


_store: Optional[NegotiationMemoryStore] = None


def get_store() -> NegotiationMemoryStore:
    global _store
    if _store is None:
        _store = NegotiationMemoryStore()
    return _store
