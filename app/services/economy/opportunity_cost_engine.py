"""
Opportunity Cost Engine — Phase 16.
Quantifies the cost of not pursuing alternative resource allocations.
Enables what-if analysis and drives smarter cognitive investment decisions.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class OppCostRecord:
    record_id:        str
    chosen_option:    str
    alt_option:       str
    resource_type:    str
    chosen_value:     float
    alt_value:        float
    opportunity_cost: float     # alt_value - chosen_value (positive = foregone value)
    regret_index:     float     # 0-1 normalised regret
    recommendation:   str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "record_id":        self.record_id,
            "chosen_option":    self.chosen_option,
            "alt_option":       self.alt_option,
            "resource_type":    self.resource_type,
            "chosen_value":     round(self.chosen_value, 4),
            "alt_value":        round(self.alt_value, 4),
            "opportunity_cost": round(self.opportunity_cost, 4),
            "regret_index":     round(self.regret_index, 3),
            "recommendation":   self.recommendation,
        }


@dataclass
class OppCostReport:
    report_id:         str
    records:           List[OppCostRecord]
    total_foregone:    float
    avg_regret_index:  float
    high_regret_count: int
    explanation:       str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id":        self.report_id,
            "records":          [r.to_dict() for r in self.records],
            "total_foregone":   round(self.total_foregone, 4),
            "avg_regret_index": round(self.avg_regret_index, 3),
            "high_regret_count": self.high_regret_count,
            "explanation":      self.explanation,
        }


def analyse(
    options: List[Dict[str, Any]],
    context: Optional[Dict[str, Any]] = None,
) -> OppCostReport:
    """
    options: list of dicts grouped by decision, each with:
        decision_id, chosen (bool), option_name, resource_type,
        expected_value, cost
    """
    by_decision: Dict[str, List[Dict[str, Any]]] = {}
    for o in options:
        did = o.get("decision_id", "default")
        by_decision.setdefault(did, []).append(o)

    records: List[OppCostRecord] = []
    total_foregone = 0.0
    high_regret = 0

    for _did, opts in by_decision.items():
        chosen = next((o for o in opts if o.get("chosen")), None)
        if not chosen:
            chosen = opts[0]
        alts = [o for o in opts if o is not chosen]
        if not alts:
            continue

        chosen_net = float(chosen.get("expected_value", 0)) - float(chosen.get("cost", 0))
        for alt in alts:
            alt_net  = float(alt.get("expected_value", 0)) - float(alt.get("cost", 0))
            opp_cost = alt_net - chosen_net
            if opp_cost <= 0:
                regret = 0.0
                rec    = "Chosen option was optimal — no regret."
            else:
                max_possible = max(
                    float(o.get("expected_value", 0)) - float(o.get("cost", 0))
                    for o in opts
                )
                regret = min(1.0, opp_cost / max(abs(max_possible), 0.001))
                if regret >= 0.70:
                    rec = f"High regret — consider switching to '{alt.get('option_name')}' next cycle."
                    high_regret += 1
                else:
                    rec = f"Moderate opportunity cost vs '{alt.get('option_name')}'. Re-evaluate quarterly."
                total_foregone += opp_cost

            records.append(OppCostRecord(
                record_id=f"oc_{uuid.uuid4().hex[:8]}",
                chosen_option=chosen.get("option_name", "chosen"),
                alt_option=alt.get("option_name", "alt"),
                resource_type=chosen.get("resource_type", "cpu"),
                chosen_value=chosen_net,
                alt_value=alt_net,
                opportunity_cost=opp_cost,
                regret_index=regret,
                recommendation=rec,
            ))

    avg_regret = sum(r.regret_index for r in records) / max(len(records), 1)
    notes = [f"Analysed {len(by_decision)} decision(s)."]
    if total_foregone > 0:
        notes.append(f"Total foregone value: {total_foregone:.2f}.")
    if high_regret:
        notes.append(f"{high_regret} high-regret decision(s) — review allocations.")

    return OppCostReport(
        report_id=f"oc_rpt_{uuid.uuid4().hex[:8]}",
        records=records,
        total_foregone=total_foregone,
        avg_regret_index=avg_regret,
        high_regret_count=high_regret,
        explanation=" ".join(notes),
    )
