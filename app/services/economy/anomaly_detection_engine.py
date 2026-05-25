"""
Anomaly Detection Engine — Phase 16.
Detects economic anomalies: unusual spending patterns, price spikes,
negotiation collusion, resource hoarding, and market manipulation.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_ZSCORE_THRESHOLD = 2.5   # Z-score > 2.5 = statistical anomaly
_PRICE_SPIKE_X    = 2.0   # price > 2× baseline = spike
_COLLUSION_AGREE  = 0.95  # agreement rate > 95% between same parties


@dataclass
class Anomaly:
    anomaly_id:  str
    anomaly_type: str    # spending_spike / price_spike / hoarding / collusion / flow_anomaly
    entity_id:   str
    severity:    str     # low / medium / high / critical
    signal:      float
    threshold:   float
    description: str
    action:      str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "anomaly_id":   self.anomaly_id,
            "anomaly_type": self.anomaly_type,
            "entity_id":    self.entity_id,
            "severity":     self.severity,
            "signal":       round(self.signal, 4),
            "threshold":    round(self.threshold, 4),
            "description":  self.description,
            "action":       self.action,
        }


@dataclass
class AnomalyReport:
    report_id:      str
    anomalies:      List[Anomaly]
    critical_count: int
    high_count:     int
    anomaly_rate:   float
    economy_stable: bool
    explanation:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":      self.report_id,
            "anomalies":      [a.to_dict() for a in self.anomalies],
            "critical_count": self.critical_count,
            "high_count":     self.high_count,
            "anomaly_rate":   round(self.anomaly_rate, 4),
            "economy_stable": self.economy_stable,
            "explanation":    self.explanation,
        }


def _zscore(values: List[float], val: float) -> float:
    if len(values) < 2:
        return 0.0
    mean  = sum(values) / len(values)
    std   = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
    return abs(val - mean) / max(std, 0.0001)


def detect(
    spending_history:   Dict[str, List[float]],  # agent_id → list of spending values
    price_history:      Dict[str, List[float]],  # resource_type → price history
    negotiation_pairs:  List[Dict[str, Any]],    # {party_a, party_b, success_rate}
    flow_volumes:       Dict[str, float],         # agent_id → volume
    context:            Optional[Dict[str, Any]] = None,
) -> AnomalyReport:
    anomalies: List[Anomaly] = []

    # 1. Spending spikes per agent
    for ag, hist in spending_history.items():
        if not hist:
            continue
        latest = hist[-1]
        z = _zscore(hist[:-1], latest) if len(hist) > 1 else 0.0
        if z >= _ZSCORE_THRESHOLD:
            sev = "critical" if z >= 4.0 else "high"
            anomalies.append(Anomaly(
                anomaly_id=f"anm_{uuid.uuid4().hex[:6]}",
                anomaly_type="spending_spike",
                entity_id=ag,
                severity=sev,
                signal=z,
                threshold=_ZSCORE_THRESHOLD,
                description=f"{ag} spending z-score={z:.2f} — unusual activity.",
                action=f"Audit {ag} spending. Freeze if unauthorised.",
            ))

    # 2. Price spikes
    for rt, hist in price_history.items():
        if len(hist) < 2:
            continue
        baseline = sum(hist[:-1]) / len(hist[:-1])
        latest   = hist[-1]
        if baseline > 0 and latest / baseline >= _PRICE_SPIKE_X:
            anomalies.append(Anomaly(
                anomaly_id=f"anm_{uuid.uuid4().hex[:6]}",
                anomaly_type="price_spike",
                entity_id=rt,
                severity="high",
                signal=latest / baseline,
                threshold=_PRICE_SPIKE_X,
                description=f"{rt} price spiked {latest/baseline:.1f}× baseline.",
                action=f"Investigate supply-side manipulation for {rt}.",
            ))

    # 3. Collusion detection
    for pair in negotiation_pairs:
        sr = float(pair.get("success_rate", 0.0))
        if sr >= _COLLUSION_AGREE:
            anomalies.append(Anomaly(
                anomaly_id=f"anm_{uuid.uuid4().hex[:6]}",
                anomaly_type="collusion",
                entity_id=f"{pair.get('party_a')}/{pair.get('party_b')}",
                severity="medium",
                signal=sr,
                threshold=_COLLUSION_AGREE,
                description=(f"Parties {pair.get('party_a')} and {pair.get('party_b')} "
                             f"agree {sr:.1%} of the time — possible collusion."),
                action="Audit negotiation records between these parties.",
            ))

    # 4. Flow volume hoarding
    if flow_volumes:
        avg_vol = sum(flow_volumes.values()) / len(flow_volumes)
        for ag, vol in flow_volumes.items():
            if avg_vol > 0 and vol / avg_vol >= 5.0:
                anomalies.append(Anomaly(
                    anomaly_id=f"anm_{uuid.uuid4().hex[:6]}",
                    anomaly_type="hoarding",
                    entity_id=ag,
                    severity="high",
                    signal=vol / avg_vol,
                    threshold=5.0,
                    description=f"{ag} flow volume {vol/avg_vol:.1f}× average — possible hoarding.",
                    action=f"Cap {ag} incoming flows. Review allocation grants.",
                ))

    crit  = sum(1 for a in anomalies if a.severity == "critical")
    high  = sum(1 for a in anomalies if a.severity == "high")
    total = max(
        sum(len(v) for v in spending_history.values()) +
        len(negotiation_pairs) + len(flow_volumes),
        1,
    )
    rate  = len(anomalies) / total
    stable = crit == 0 and high <= 2

    return AnomalyReport(
        report_id=f"anom_{uuid.uuid4().hex[:8]}",
        anomalies=anomalies,
        critical_count=crit,
        high_count=high,
        anomaly_rate=rate,
        economy_stable=stable,
        explanation=(f"{len(anomalies)} anomaly(ies) detected. "
                     f"Economy {'stable' if stable else 'UNSTABLE'}."),
    )
