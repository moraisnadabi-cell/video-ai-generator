"""
Compute Efficiency Engine — Phase 16.
Tracks compute usage vs actual output per agent.
Detects waste, fragmentation, idle allocations, and scoring inefficiency.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_WASTE_THRESHOLD      = 0.30   # >30% idle = wasteful
_FRAG_THRESHOLD       = 0.20   # >20% fragmentation = needs compaction
_EFFICIENCY_FLOOR     = 0.50   # below this triggers recommendation


@dataclass
class AgentEfficiencyRecord:
    agent_id:          str
    resource_type:     str
    allocated:         float
    consumed:          float
    idle:              float
    efficiency:        float      # consumed/allocated
    waste_pct:         float
    status:            str        # efficient / wasteful / idle / fragmented
    recommendation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id":       self.agent_id,
            "resource_type":  self.resource_type,
            "allocated":      round(self.allocated, 3),
            "consumed":       round(self.consumed, 3),
            "idle":           round(self.idle, 3),
            "efficiency":     round(self.efficiency, 4),
            "waste_pct":      round(self.waste_pct, 3),
            "status":         self.status,
            "recommendation": self.recommendation,
        }


@dataclass
class EfficiencyReport:
    report_id:          str
    records:            List[AgentEfficiencyRecord]
    global_efficiency:  float
    wasted_compute:     float
    fragmented_agents:  List[str]
    idle_agents:        List[str]
    reclaim_potential:  float
    explanation:        str
    ts:                 float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":         self.report_id,
            "records":           [r.to_dict() for r in self.records],
            "global_efficiency": round(self.global_efficiency, 4),
            "wasted_compute":    round(self.wasted_compute, 3),
            "fragmented_agents": self.fragmented_agents,
            "idle_agents":       self.idle_agents,
            "reclaim_potential": round(self.reclaim_potential, 3),
            "explanation":       self.explanation,
            "ts":                self.ts,
        }


def assess(
    allocations: List[Dict[str, Any]],
    context:     Optional[Dict[str, Any]] = None,
) -> EfficiencyReport:
    """
    allocations: list of dicts with keys:
        agent_id, resource_type, allocated, consumed
    """
    records: List[AgentEfficiencyRecord] = []
    total_alloc = total_consumed = total_idle = 0.0
    fragmented: List[str] = []
    idle: List[str] = []

    for a in allocations:
        alloc    = float(a.get("allocated", 0.0))
        consumed = float(a.get("consumed", 0.0))
        agent_id = a.get("agent_id", "unknown")
        rtype    = a.get("resource_type", "cpu")

        if alloc <= 0:
            continue
        idle_amt  = max(0.0, alloc - consumed)
        eff       = min(1.0, consumed / alloc)
        waste_pct = idle_amt / alloc

        if waste_pct > _WASTE_THRESHOLD and eff < _EFFICIENCY_FLOOR:
            status = "wasteful"
            rec    = f"Reclaim {idle_amt:.1f} units from {agent_id} — >30% idle."
            fragmented.append(agent_id)
        elif eff < 0.10:
            status = "idle"
            rec    = f"Agent {agent_id} barely consuming allocated {rtype}. Consider deallocation."
            idle.append(agent_id)
        elif waste_pct > _FRAG_THRESHOLD:
            status = "fragmented"
            rec    = f"Fragmentation detected for {agent_id}. Compact allocation."
            fragmented.append(agent_id)
        else:
            status = "efficient"
            rec    = f"{agent_id} efficiently using {rtype}."

        records.append(AgentEfficiencyRecord(
            agent_id=agent_id, resource_type=rtype,
            allocated=alloc, consumed=consumed, idle=idle_amt,
            efficiency=eff, waste_pct=waste_pct,
            status=status, recommendation=rec,
        ))
        total_alloc   += alloc
        total_consumed += consumed
        total_idle    += idle_amt

    global_eff      = (total_consumed / total_alloc) if total_alloc > 0 else 1.0
    reclaim_pot     = total_idle * 0.70   # can safely reclaim 70% of idle
    notes = []
    if global_eff < _EFFICIENCY_FLOOR:
        notes.append(f"Global efficiency critically low ({global_eff:.1%}). Mass reallocation advised.")
    elif fragmented:
        notes.append(f"{len(set(fragmented))} agent(s) fragmented. Compaction recommended.")
    else:
        notes.append(f"Compute efficiency nominal ({global_eff:.1%}).")

    return EfficiencyReport(
        report_id=f"eff_{uuid.uuid4().hex[:10]}",
        records=records,
        global_efficiency=global_eff,
        wasted_compute=total_idle,
        fragmented_agents=list(set(fragmented)),
        idle_agents=list(set(idle)),
        reclaim_potential=reclaim_pot,
        explanation=" ".join(notes),
    )
