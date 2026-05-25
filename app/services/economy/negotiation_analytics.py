"""
Negotiation Analytics — Phase 16.
Produces analytics on negotiation outcomes: success rates,
duration distributions, protocol effectiveness, and agent performance.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class NegotiationAnalyticsReport:
    report_id:           str
    total_negotiations:  int
    success_rate:        float
    avg_rounds:          float
    avg_duration_ms:     float
    by_protocol:         Dict[str, Dict[str, Any]]
    by_resource_type:    Dict[str, Dict[str, Any]]
    top_negotiators:     List[str]
    poor_negotiators:    List[str]
    insight:             str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":          self.report_id,
            "total_negotiations": self.total_negotiations,
            "success_rate":       round(self.success_rate, 3),
            "avg_rounds":         round(self.avg_rounds, 2),
            "avg_duration_ms":    round(self.avg_duration_ms, 1),
            "by_protocol":        self.by_protocol,
            "by_resource_type":   self.by_resource_type,
            "top_negotiators":    self.top_negotiators,
            "poor_negotiators":   self.poor_negotiators,
            "insight":            self.insight,
        }


def analyse(
    records: List[Dict[str, Any]],
    context: Optional[Dict[str, Any]] = None,
) -> NegotiationAnalyticsReport:
    """
    records: list of negotiation record dicts with:
        negotiation_id, initiator, outcome, rounds, duration_ms,
        protocol, resource_type, agreed_qty, requested_qty
    """
    if not records:
        return NegotiationAnalyticsReport(
            report_id=f"na_{uuid.uuid4().hex[:8]}",
            total_negotiations=0, success_rate=0.0, avg_rounds=0.0,
            avg_duration_ms=0.0, by_protocol={}, by_resource_type={},
            top_negotiators=[], poor_negotiators=[],
            insight="No negotiation data available.",
        )

    total   = len(records)
    succ    = sum(1 for r in records if r.get("outcome") == "success")
    sr      = succ / total
    avg_r   = sum(int(r.get("rounds", 1)) for r in records) / total
    avg_dur = sum(float(r.get("duration_ms", 0)) for r in records) / total

    # By protocol
    by_proto: Dict[str, Dict[str, Any]] = {}
    for r in records:
        proto = r.get("protocol", "unknown")
        if proto not in by_proto:
            by_proto[proto] = {"total": 0, "success": 0, "avg_rounds": 0.0}
        by_proto[proto]["total"]   += 1
        by_proto[proto]["success"] += 1 if r.get("outcome") == "success" else 0
        by_proto[proto]["avg_rounds"] += int(r.get("rounds", 1))
    for p in by_proto:
        t = by_proto[p]["total"]
        by_proto[p]["success_rate"] = round(by_proto[p]["success"] / t, 3)
        by_proto[p]["avg_rounds"]   = round(by_proto[p]["avg_rounds"] / t, 2)
        del by_proto[p]["success"]

    # By resource type
    by_rt: Dict[str, Dict[str, Any]] = {}
    for r in records:
        rt = r.get("resource_type", "unknown")
        if rt not in by_rt:
            by_rt[rt] = {"total": 0, "success": 0}
        by_rt[rt]["total"]   += 1
        by_rt[rt]["success"] += 1 if r.get("outcome") == "success" else 0
    for rt in by_rt:
        by_rt[rt]["success_rate"] = round(by_rt[rt]["success"] / by_rt[rt]["total"], 3)
        del by_rt[rt]["success"]

    # Agent performance
    agent_stats: Dict[str, Dict[str, int]] = {}
    for r in records:
        ag = r.get("initiator", "unknown")
        agent_stats.setdefault(ag, {"total": 0, "success": 0})
        agent_stats[ag]["total"]   += 1
        agent_stats[ag]["success"] += 1 if r.get("outcome") == "success" else 0
    agent_sr = {k: v["success"] / max(v["total"], 1) for k, v in agent_stats.items()}
    top  = sorted(agent_sr, key=lambda k: -agent_sr[k])[:3]
    poor = [k for k in sorted(agent_sr, key=lambda k: agent_sr[k])[:3] if agent_sr[k] < 0.50]

    if sr >= 0.80:
        insight = "Negotiation system highly effective. Protocols well-calibrated."
    elif sr >= 0.60:
        insight = "Moderate success rate. Review protocols for low-success resource types."
    else:
        insight = "Low negotiation success rate. Adjust reserve prices and bidding strategies."

    return NegotiationAnalyticsReport(
        report_id=f"na_{uuid.uuid4().hex[:8]}",
        total_negotiations=total,
        success_rate=sr,
        avg_rounds=avg_r,
        avg_duration_ms=avg_dur,
        by_protocol=by_proto,
        by_resource_type=by_rt,
        top_negotiators=top,
        poor_negotiators=poor,
        insight=insight,
    )
