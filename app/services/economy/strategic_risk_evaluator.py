"""
Strategic Risk Evaluator — Phase 16.
Assesses risk dimensions of cognitive economy decisions:
volatility, dependency, reversibility, cascade probability,
and systemic exposure.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_RISK_DIMENSIONS = ["volatility", "dependency", "reversibility",
                    "cascade_probability", "systemic_exposure"]


@dataclass
class RiskProfile:
    profile_id:        str
    entity_id:         str
    volatility:        float    # how unpredictable the outcome is
    dependency:        float    # reliance on external/shared resources
    reversibility:     float    # how easy to undo (1=fully reversible)
    cascade_prob:      float    # likelihood of triggering cascade failures
    systemic_exposure: float    # how widely this affects the broader system
    composite_risk:    float    # 0=no risk, 1=maximum risk
    risk_band:         str      # low / medium / high / critical
    mitigations:       List[str]
    explanation:       str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "profile_id":        self.profile_id,
            "entity_id":         self.entity_id,
            "volatility":        round(self.volatility, 3),
            "dependency":        round(self.dependency, 3),
            "reversibility":     round(self.reversibility, 3),
            "cascade_prob":      round(self.cascade_prob, 3),
            "systemic_exposure": round(self.systemic_exposure, 3),
            "composite_risk":    round(self.composite_risk, 3),
            "risk_band":         self.risk_band,
            "mitigations":       self.mitigations,
            "explanation":       self.explanation,
        }


@dataclass
class RiskAssessment:
    assessment_id: str
    profiles:      List[RiskProfile]
    avg_risk:      float
    critical_count: int
    high_count:    int
    portfolio_risk: float
    explanation:   str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "assessment_id": self.assessment_id,
            "profiles":      [p.to_dict() for p in self.profiles],
            "avg_risk":      round(self.avg_risk, 3),
            "critical_count": self.critical_count,
            "high_count":    self.high_count,
            "portfolio_risk": round(self.portfolio_risk, 3),
            "explanation":   self.explanation,
        }


def _mitigations(risk: float, dims: Dict[str, float]) -> List[str]:
    m = []
    if dims.get("volatility", 0) >= 0.70:
        m.append("Apply hedging — diversify compute sources.")
    if dims.get("dependency", 0) >= 0.70:
        m.append("Reduce single-point dependencies. Add fallback providers.")
    if dims.get("cascade_prob", 0) >= 0.60:
        m.append("Implement circuit-breaker before deploying.")
    if dims.get("systemic_exposure", 0) >= 0.60:
        m.append("Stage rollout with canary testing to limit blast radius.")
    if not m:
        m.append("Standard monitoring sufficient.")
    return m


def assess(
    entities: List[Dict[str, Any]],
    context:  Optional[Dict[str, Any]] = None,
) -> RiskAssessment:
    """
    entities: list of dicts with entity_id and optional risk dimension overrides:
        volatility, dependency, reversibility, cascade_prob, systemic_exposure
    """
    profiles: List[RiskProfile] = []
    crit = high = 0

    for e in entities:
        eid  = e.get("entity_id", f"ent_{uuid.uuid4().hex[:6]}")
        dims = {
            "volatility":        float(e.get("volatility",        0.40)),
            "dependency":        float(e.get("dependency",        0.30)),
            "reversibility":     float(e.get("reversibility",     0.70)),
            "cascade_prob":      float(e.get("cascade_prob",      0.20)),
            "systemic_exposure": float(e.get("systemic_exposure", 0.25)),
        }
        # Reversibility is protective — high reversibility lowers risk
        irrev = 1.0 - dims["reversibility"]
        comp  = (
            dims["volatility"]        * 0.25 +
            dims["dependency"]        * 0.20 +
            irrev                     * 0.20 +
            dims["cascade_prob"]      * 0.20 +
            dims["systemic_exposure"] * 0.15
        )
        comp = round(min(1.0, comp), 3)

        if comp >= 0.75:
            band = "critical"; crit += 1
        elif comp >= 0.55:
            band = "high"; high += 1
        elif comp >= 0.30:
            band = "medium"
        else:
            band = "low"

        profiles.append(RiskProfile(
            profile_id=f"rp_{uuid.uuid4().hex[:8]}",
            entity_id=eid,
            volatility=dims["volatility"],
            dependency=dims["dependency"],
            reversibility=dims["reversibility"],
            cascade_prob=dims["cascade_prob"],
            systemic_exposure=dims["systemic_exposure"],
            composite_risk=comp,
            risk_band=band,
            mitigations=_mitigations(comp, dims),
            explanation=f"{eid} risk={comp:.3f} ({band}).",
        ))

    avg_risk = sum(p.composite_risk for p in profiles) / max(len(profiles), 1)
    # Portfolio risk is higher than average due to correlation
    portfolio = min(1.0, avg_risk * 1.15)

    return RiskAssessment(
        assessment_id=f"ra_{uuid.uuid4().hex[:10]}",
        profiles=profiles,
        avg_risk=avg_risk,
        critical_count=crit,
        high_count=high,
        portfolio_risk=portfolio,
        explanation=(f"Risk assessed for {len(profiles)} entity(ies). "
                     f"Portfolio risk: {portfolio:.3f}. "
                     f"{crit} critical, {high} high."),
    )
