"""
Opportunity Scoring Engine — Phase 16.
Master orchestrator for strategic opportunity analysis:
detects, scores, ranks, and simulates cognitive economy opportunities.
Integrates risk evaluation, forecasting, graph analysis, and LTV prediction.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.services.economy import strategic_risk_evaluator    as _risk
from app.services.economy import economic_forecasting_engine as _fc
from app.services.economy import priority_opportunity_graph  as _graph
from app.services.economy import long_term_value_predictor   as _ltv

logger = logging.getLogger(__name__)


@dataclass
class ScoredOpportunity:
    opportunity_id: str
    description:    str
    category:       str
    raw_score:      float
    risk_score:     float
    roi_estimate:   float
    ltv_estimate:   float
    time_horizon:   str
    confidence:     float
    composite:      float
    rank:           str         # S / A / B / C / D
    recommendations: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "opportunity_id":  self.opportunity_id,
            "description":     self.description,
            "category":        self.category,
            "raw_score":       round(self.raw_score, 3),
            "risk_score":      round(self.risk_score, 3),
            "roi_estimate":    round(self.roi_estimate, 3),
            "ltv_estimate":    round(self.ltv_estimate, 3),
            "time_horizon":    self.time_horizon,
            "confidence":      round(self.confidence, 3),
            "composite":       round(self.composite, 4),
            "rank":            self.rank,
            "recommendations": self.recommendations,
        }


@dataclass
class OpportunityScoringResult:
    result_id:       str
    opportunities:   List[ScoredOpportunity]
    top_opportunity: Optional[str]
    risk_assessment: Dict[str, Any]
    forecast:        Dict[str, Any]
    graph:           Dict[str, Any]
    ltv_predictions: List[Dict[str, Any]]
    portfolio_score: float
    explanation:     str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "result_id":       self.result_id,
            "opportunities":   [o.to_dict() for o in self.opportunities],
            "top_opportunity": self.top_opportunity,
            "risk_assessment": self.risk_assessment,
            "forecast":        self.forecast,
            "graph":           self.graph,
            "ltv_predictions": self.ltv_predictions,
            "portfolio_score": round(self.portfolio_score, 3),
            "explanation":     self.explanation,
        }


def evaluate(
    opportunities:   List[Dict[str, Any]],
    history_by_type: Optional[Dict[str, List[float]]] = None,
    context:         Optional[Dict[str, Any]] = None,
) -> OpportunityScoringResult:
    """
    opportunities: list of dicts with:
        opportunity_id, description, category, score (0-1),
        roi_estimate, cost, initial_value, growth_rate,
        risk dimensions: volatility, dependency, reversibility,
                         cascade_prob, systemic_exposure
        time_horizon (short/medium/long), confidence
    """
    # Risk assessment
    risk_entities = [
        {"entity_id": o.get("opportunity_id", f"opp_{i}"),
         "volatility":        o.get("volatility", 0.40),
         "dependency":        o.get("dependency", 0.30),
         "reversibility":     o.get("reversibility", 0.70),
         "cascade_prob":      o.get("cascade_prob", 0.20),
         "systemic_exposure": o.get("systemic_exposure", 0.25)}
        for i, o in enumerate(opportunities)
    ]
    risk_report = _risk.assess(risk_entities, context)
    risk_by_id  = {p.entity_id: p.composite_risk for p in risk_report.profiles}

    # Forecasting
    hist = history_by_type or {"cpu": [1.0, 1.1, 1.2], "inference": [2.0, 2.1, 2.3]}
    fc_report = _fc.forecast(hist, horizon=6, context=context)

    # Graph
    graph_nodes = [
        {"node_id":      o.get("opportunity_id", f"opp_{i}"),
         "label":        o.get("description", "unknown")[:40],
         "score":        float(o.get("score", 0.5)),
         "category":     o.get("category", "general"),
         "dependencies": o.get("dependencies", [])}
        for i, o in enumerate(opportunities)
    ]
    graph_result = _graph.build(graph_nodes, context)

    # LTV predictions
    ltv_inputs = [
        {"investment_id":  o.get("opportunity_id", f"opp_{i}"),
         "cost":           float(o.get("cost", 1.0)),
         "initial_value":  float(o.get("initial_value", 1.5)),
         "growth_rate":    float(o.get("growth_rate", 0.10)),
         "periods":        12}
        for i, o in enumerate(opportunities)
    ]
    ltv_preds = _ltv.predict_batch(ltv_inputs, context)
    ltv_by_id = {p.investment_id: p.expected_ltv for p in ltv_preds}

    # Score each opportunity
    scored: List[ScoredOpportunity] = []
    for i, o in enumerate(opportunities):
        oid       = o.get("opportunity_id", f"opp_{i}")
        raw       = float(o.get("score", 0.5))
        risk      = risk_by_id.get(oid, 0.40)
        roi       = float(o.get("roi_estimate", 1.0))
        ltv_v     = ltv_by_id.get(oid, roi)
        conf      = float(o.get("confidence", 0.70))

        composite = (
            raw    * 0.30 +
            (1 - risk) * 0.25 +
            min(roi / 3.0, 1.0) * 0.20 +
            min(ltv_v / 5.0, 1.0) * 0.15 +
            conf   * 0.10
        )
        composite = round(min(1.0, composite), 4)

        if composite >= 0.85:   rank = "S"
        elif composite >= 0.70: rank = "A"
        elif composite >= 0.55: rank = "B"
        elif composite >= 0.40: rank = "C"
        else:                   rank = "D"

        recs = []
        if risk > 0.60:
            recs.append("Mitigate risk before investing.")
        if roi < 1.20:
            recs.append("ROI below target — re-evaluate or redesign.")
        if conf < 0.50:
            recs.append("Low confidence — gather more data before committing.")
        if not recs:
            recs.append("Opportunity validated — proceed with allocation.")

        scored.append(ScoredOpportunity(
            opportunity_id=oid,
            description=o.get("description", ""),
            category=o.get("category", "general"),
            raw_score=raw,
            risk_score=risk,
            roi_estimate=roi,
            ltv_estimate=ltv_v,
            time_horizon=o.get("time_horizon", "medium"),
            confidence=conf,
            composite=composite,
            rank=rank,
            recommendations=recs,
        ))

    scored.sort(key=lambda s: -s.composite)
    top = scored[0].opportunity_id if scored else None
    portfolio = sum(s.composite for s in scored) / max(len(scored), 1)

    return OpportunityScoringResult(
        result_id=f"osc_{uuid.uuid4().hex[:10]}",
        opportunities=scored,
        top_opportunity=top,
        risk_assessment=risk_report.to_dict(),
        forecast=fc_report.to_dict(),
        graph=graph_result.to_dict(),
        ltv_predictions=[p.to_dict() for p in ltv_preds],
        portfolio_score=portfolio,
        explanation=(f"Evaluated {len(scored)} opportunity(ies). "
                     f"Top: {top} (composite={scored[0].composite:.3f}). "
                     f"Portfolio score: {portfolio:.3f}.") if scored else
                    "No opportunities submitted.",
    )
