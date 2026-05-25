"""
Long-Term Value Predictor — Phase 16.
Predicts long-term value of cognitive investments using
discounted cash flow analogy, compounding growth models,
and strategic alignment decay over time.
"""
from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_DISCOUNT_RATE    = 0.08    # 8% per period discount
_GROWTH_DAMPENING = 0.85    # growth dampens by 15% each period
_ALIGNMENT_DECAY  = 0.92    # strategic alignment decays by 8% each period


@dataclass
class LTVScenario:
    scenario_id:     str
    scenario_name:   str
    periods:         int
    total_value:     float
    discounted_value: float
    peak_period:     int
    value_at_peak:   float
    break_even_period: Optional[int]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_id":       self.scenario_id,
            "scenario_name":     self.scenario_name,
            "periods":           self.periods,
            "total_value":       round(self.total_value, 3),
            "discounted_value":  round(self.discounted_value, 3),
            "peak_period":       self.peak_period,
            "value_at_peak":     round(self.value_at_peak, 3),
            "break_even_period": self.break_even_period,
        }


@dataclass
class LTVPrediction:
    prediction_id:   str
    investment_id:   str
    initial_cost:    float
    base_scenario:   LTVScenario
    optimistic:      LTVScenario
    pessimistic:     LTVScenario
    expected_ltv:    float     # weighted average of scenarios
    ltv_cost_ratio:  float
    recommendation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "prediction_id":  self.prediction_id,
            "investment_id":  self.investment_id,
            "initial_cost":   round(self.initial_cost, 4),
            "base_scenario":  self.base_scenario.to_dict(),
            "optimistic":     self.optimistic.to_dict(),
            "pessimistic":    self.pessimistic.to_dict(),
            "expected_ltv":   round(self.expected_ltv, 3),
            "ltv_cost_ratio": round(self.ltv_cost_ratio, 3),
            "recommendation": self.recommendation,
        }


def _compute_scenario(
    initial_value: float,
    growth_rate:   float,
    periods:       int,
    cost:          float,
    name:          str,
) -> LTVScenario:
    values: List[float] = []
    current = initial_value
    for i in range(periods):
        disc  = current / ((1 + _DISCOUNT_RATE) ** (i + 1))
        align = _ALIGNMENT_DECAY ** i
        values.append(disc * align)
        current *= (1 + growth_rate * (_GROWTH_DAMPENING ** i))

    total   = sum(values)
    disc_v  = sum(v / ((1 + _DISCOUNT_RATE) ** (i + 1)) for i, v in enumerate(values))
    peak_i  = max(range(len(values)), key=lambda i: values[i])
    cum     = 0.0
    break_even: Optional[int] = None
    for i, v in enumerate(values):
        cum += v
        if cum >= cost and break_even is None:
            break_even = i + 1

    return LTVScenario(
        scenario_id=f"sc_{uuid.uuid4().hex[:6]}",
        scenario_name=name,
        periods=periods,
        total_value=total,
        discounted_value=disc_v,
        peak_period=peak_i + 1,
        value_at_peak=values[peak_i],
        break_even_period=break_even,
    )


def predict(
    investment_id: str,
    initial_cost:  float,
    initial_value: float,
    base_growth:   float = 0.10,
    periods:       int   = 12,
    context:       Optional[Dict[str, Any]] = None,
) -> LTVPrediction:
    base_s  = _compute_scenario(initial_value, base_growth,          periods, initial_cost, "base")
    opt_s   = _compute_scenario(initial_value, base_growth * 1.50,   periods, initial_cost, "optimistic")
    pess_s  = _compute_scenario(initial_value, base_growth * 0.40,   periods, initial_cost, "pessimistic")

    # Expected: 50% base, 25% optimistic, 25% pessimistic
    expected = (base_s.discounted_value * 0.50 +
                opt_s.discounted_value  * 0.25 +
                pess_s.discounted_value * 0.25)

    ratio = expected / max(initial_cost, 0.001)

    if ratio >= 3.0:
        rec = "Exceptional long-term value. Prioritise this investment."
    elif ratio >= 2.0:
        rec = "Strong long-term value. Approve with confidence."
    elif ratio >= 1.0:
        rec = "Positive but modest long-term return. Approve if strategically aligned."
    else:
        rec = "Negative expected LTV. Decline or redesign before approving."

    return LTVPrediction(
        prediction_id=f"ltv_{uuid.uuid4().hex[:10]}",
        investment_id=investment_id,
        initial_cost=initial_cost,
        base_scenario=base_s,
        optimistic=opt_s,
        pessimistic=pess_s,
        expected_ltv=expected,
        ltv_cost_ratio=ratio,
        recommendation=rec,
    )


def predict_batch(
    investments: List[Dict[str, Any]],
    context:     Optional[Dict[str, Any]] = None,
) -> List[LTVPrediction]:
    return [
        predict(
            investment_id=inv.get("investment_id", f"inv_{uuid.uuid4().hex[:6]}"),
            initial_cost=float(inv.get("cost", 1.0)),
            initial_value=float(inv.get("initial_value", 1.0)),
            base_growth=float(inv.get("growth_rate", 0.10)),
            periods=int(inv.get("periods", 12)),
            context=context,
        )
        for inv in investments
    ]
