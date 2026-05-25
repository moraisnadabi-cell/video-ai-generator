"""
Economic Forecasting Engine — Phase 16.
Forecasts future resource demand, price trends, and budget pressure
using exponential smoothing and trend extrapolation over a configurable horizon.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_SMOOTHING_ALPHA = 0.30   # EMA smoothing factor
_TREND_WEIGHT    = 0.20   # weight for trend component


@dataclass
class ForecastPoint:
    period:    int
    value:     float
    lower:     float
    upper:     float

    def to_dict(self) -> Dict[str, Any]:
        return {"period": self.period, "value": round(self.value, 3),
                "lower": round(self.lower, 3), "upper": round(self.upper, 3)}


@dataclass
class ResourceForecast:
    resource_type: str
    horizon:       int
    current:       float
    points:        List[ForecastPoint]
    trend:         str        # rising / stable / declining
    peak_period:   int
    confidence:    float
    recommendation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "resource_type":  self.resource_type,
            "horizon":        self.horizon,
            "current":        round(self.current, 3),
            "points":         [p.to_dict() for p in self.points],
            "trend":          self.trend,
            "peak_period":    self.peak_period,
            "confidence":     round(self.confidence, 3),
            "recommendation": self.recommendation,
        }


@dataclass
class EconomicForecastReport:
    forecast_id:  str
    forecasts:    List[ResourceForecast]
    rising_types: List[str]
    stable_types: List[str]
    declining_types: List[str]
    budget_pressure_index: float
    explanation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "forecast_id":            self.forecast_id,
            "forecasts":              [f.to_dict() for f in self.forecasts],
            "rising_types":           self.rising_types,
            "stable_types":           self.stable_types,
            "declining_types":        self.declining_types,
            "budget_pressure_index":  round(self.budget_pressure_index, 3),
            "explanation":            self.explanation,
        }


def _ema_forecast(history: List[float], horizon: int, alpha: float = _SMOOTHING_ALPHA) -> List[float]:
    if not history:
        return [0.0] * horizon
    smoothed = history[0]
    for h in history[1:]:
        smoothed = alpha * h + (1 - alpha) * smoothed
    # Trend: last 3 points
    if len(history) >= 3:
        trend = (history[-1] - history[-3]) / 2.0
    else:
        trend = 0.0

    forecasts = []
    current = smoothed
    for i in range(horizon):
        current = current + trend * _TREND_WEIGHT
        forecasts.append(max(0.0, current))
    return forecasts


def forecast(
    history_by_type: Dict[str, List[float]],   # resource_type → list of historical demand values
    horizon:         int = 6,
    context:         Optional[Dict[str, Any]] = None,
) -> EconomicForecastReport:
    resource_forecasts: List[ResourceForecast] = []
    rising: List[str] = []
    stable: List[str] = []
    declining: List[str] = []
    pressure_sum = 0.0

    for rtype, hist in history_by_type.items():
        if not hist:
            hist = [1.0]
        current = hist[-1]
        pts_raw = _ema_forecast(hist, horizon)
        # Uncertainty band: ±10% + grows with horizon
        pts = [ForecastPoint(
            period=i + 1,
            value=v,
            lower=v * max(0.0, 1.0 - 0.05 * (i + 1)),
            upper=v * (1.0 + 0.05 * (i + 1)),
        ) for i, v in enumerate(pts_raw)]

        if pts and current > 0:
            end_val = pts[-1].value
            ratio   = end_val / current
            if ratio >= 1.10:
                trend = "rising"; rising.append(rtype)
            elif ratio <= 0.90:
                trend = "declining"; declining.append(rtype)
            else:
                trend = "stable"; stable.append(rtype)
        else:
            trend = "stable"; stable.append(rtype)

        peak_period = max(range(len(pts)), key=lambda i: pts[i].value) + 1 if pts else 1
        confidence  = max(0.50, 0.95 - 0.05 * len(hist))  # less history = less confidence

        if trend == "rising":
            rec = f"Scale {rtype} in advance of rising demand. Pre-position resources."
        elif trend == "declining":
            rec = f"{rtype} demand declining — reduce capacity for cost savings."
        else:
            rec = f"{rtype} demand stable. Maintain current allocation."

        pressure_sum += pts_raw[-1] / max(current, 0.001) if pts_raw else 1.0
        resource_forecasts.append(ResourceForecast(
            resource_type=rtype, horizon=horizon, current=current,
            points=pts, trend=trend, peak_period=peak_period,
            confidence=confidence, recommendation=rec,
        ))

    n = max(len(resource_forecasts), 1)
    pressure_idx = min(1.0, (pressure_sum / n - 1.0) * 2.0)

    return EconomicForecastReport(
        forecast_id=f"fc_{uuid.uuid4().hex[:10]}",
        forecasts=resource_forecasts,
        rising_types=rising,
        stable_types=stable,
        declining_types=declining,
        budget_pressure_index=max(0.0, pressure_idx),
        explanation=(f"Forecast over {horizon} periods for {n} resource type(s). "
                     f"Rising: {len(rising)}, Stable: {len(stable)}, "
                     f"Declining: {len(declining)}."),
    )
