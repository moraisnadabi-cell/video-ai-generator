"""
Resource Flow Monitor — Phase 16.
Tracks resource flows between agents, identifies bottlenecks,
and detects anomalous flow patterns.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MAX_FLOW_RECORDS = 500


@dataclass
class FlowRecord:
    flow_id:       str
    from_agent:    str
    to_agent:      str
    resource_type: str
    quantity:      float
    flow_type:     str     # allocation / trade / share / transfer
    ts:            float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "flow_id":       self.flow_id,
            "from_agent":    self.from_agent,
            "to_agent":      self.to_agent,
            "resource_type": self.resource_type,
            "quantity":      round(self.quantity, 3),
            "flow_type":     self.flow_type,
            "ts":            self.ts,
        }


@dataclass
class FlowReport:
    report_id:        str
    total_flows:      int
    volume_by_type:   Dict[str, float]
    top_senders:      List[str]
    top_receivers:    List[str]
    bottlenecks:      List[Dict[str, Any]]
    flow_rate:        float    # flows per second
    recent_flows:     List[Dict[str, Any]]
    explanation:      str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":      self.report_id,
            "total_flows":    self.total_flows,
            "volume_by_type": {k: round(v, 3) for k, v in self.volume_by_type.items()},
            "top_senders":    self.top_senders,
            "top_receivers":  self.top_receivers,
            "bottlenecks":    self.bottlenecks,
            "flow_rate":      round(self.flow_rate, 4),
            "recent_flows":   self.recent_flows,
            "explanation":    self.explanation,
        }


class ResourceFlowMonitor:
    def __init__(self) -> None:
        self._flows: List[FlowRecord] = []
        self._lock  = asyncio.Lock()
        self._start = time.time()

    async def record(
        self, from_agent: str, to_agent: str,
        resource_type: str, quantity: float, flow_type: str = "allocation",
    ) -> str:
        async with self._lock:
            rec = FlowRecord(
                flow_id=f"fl_{uuid.uuid4().hex[:8]}",
                from_agent=from_agent, to_agent=to_agent,
                resource_type=resource_type, quantity=quantity, flow_type=flow_type,
            )
            self._flows.append(rec)
            if len(self._flows) > _MAX_FLOW_RECORDS:
                self._flows = self._flows[-_MAX_FLOW_RECORDS:]
            return rec.flow_id

    def report(self) -> FlowReport:
        flows = list(self._flows)
        vol: Dict[str, float] = {}
        sender_count:   Dict[str, float] = {}
        receiver_count: Dict[str, float] = {}

        for f in flows:
            vol[f.resource_type] = vol.get(f.resource_type, 0.0) + f.quantity
            sender_count[f.from_agent]   = sender_count.get(f.from_agent, 0.0)   + f.quantity
            receiver_count[f.to_agent]   = receiver_count.get(f.to_agent, 0.0)   + f.quantity

        top_senders   = sorted(sender_count,   key=lambda k: -sender_count[k])[:3]
        top_receivers = sorted(receiver_count, key=lambda k: -receiver_count[k])[:3]

        # Bottlenecks: resource types where a single agent handles >50% of flow
        bottlenecks = []
        for rt, total in vol.items():
            by_agent: Dict[str, float] = {}
            for f in flows:
                if f.resource_type == rt:
                    by_agent[f.to_agent] = by_agent.get(f.to_agent, 0.0) + f.quantity
            if total > 0:
                for ag, v in by_agent.items():
                    if v / total > 0.50:
                        bottlenecks.append({"resource_type": rt, "agent": ag,
                                            "share": round(v / total, 3)})

        elapsed   = max(time.time() - self._start, 1.0)
        flow_rate = len(flows) / elapsed

        return FlowReport(
            report_id=f"fr_{uuid.uuid4().hex[:8]}",
            total_flows=len(flows),
            volume_by_type=vol,
            top_senders=top_senders,
            top_receivers=top_receivers,
            bottlenecks=bottlenecks,
            flow_rate=flow_rate,
            recent_flows=[f.to_dict() for f in flows[-10:]],
            explanation=(f"{len(flows)} flows tracked. "
                         f"{len(bottlenecks)} bottleneck(s) detected."),
        )


_monitor: Optional[ResourceFlowMonitor] = None


def get_monitor() -> ResourceFlowMonitor:
    global _monitor
    if _monitor is None:
        _monitor = ResourceFlowMonitor()
    return _monitor


def report() -> FlowReport:
    return get_monitor().report()
