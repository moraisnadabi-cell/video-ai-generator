"""
Strategy Simulator — pure scenario comparison engine.

Simulates the estimated impact of alternative content strategies
against the current baseline, producing comparative scoring.

Design:
  - Pure function: no DB access
  - Scenario isolation: each scenario is independent
  - Explainable outputs: every score has a rationale
  - No auto-publishing: outputs are advisory only
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Scenario types
SCENARIOS = [
    "hook_rotation",
    "pacing_tightened",
    "cta_moved_earlier",
    "duration_shortened",
    "duration_extended",
    "emotional_intensity_raised",
    "emotional_intensity_lowered",
]

# Impact multipliers per scenario on each metric (relative to baseline)
_SCENARIO_IMPACTS: Dict[str, Dict[str, float]] = {
    "hook_rotation": {
        "completion_rate": +0.08,
        "engagement_rate": +0.12,
        "viral_score":     +0.10,
        "retention_risk":  -0.15,
    },
    "pacing_tightened": {
        "completion_rate": +0.06,
        "engagement_rate": +0.04,
        "viral_score":     +0.05,
        "retention_risk":  -0.08,
    },
    "cta_moved_earlier": {
        "completion_rate": -0.03,
        "engagement_rate": +0.07,
        "viral_score":     +0.03,
        "retention_risk":  -0.05,
    },
    "duration_shortened": {
        "completion_rate": +0.12,
        "engagement_rate": +0.05,
        "viral_score":     +0.04,
        "retention_risk":  -0.10,
    },
    "duration_extended": {
        "completion_rate": -0.10,
        "engagement_rate": -0.02,
        "viral_score":     -0.05,
        "retention_risk":  +0.12,
    },
    "emotional_intensity_raised": {
        "completion_rate": +0.05,
        "engagement_rate": +0.15,
        "viral_score":     +0.12,
        "retention_risk":  -0.05,
    },
    "emotional_intensity_lowered": {
        "completion_rate": +0.03,
        "engagement_rate": -0.08,
        "viral_score":     -0.06,
        "retention_risk":  +0.05,
    },
}

_SCENARIO_LABELS: Dict[str, str] = {
    "hook_rotation":              "Rotate to a fresh hook style",
    "pacing_tightened":           "Tighten content pacing",
    "cta_moved_earlier":          "Move CTA to the 60% mark",
    "duration_shortened":         "Reduce video to 30–45s",
    "duration_extended":          "Extend video to 60–90s",
    "emotional_intensity_raised": "Raise emotional intensity",
    "emotional_intensity_lowered":"Lower emotional intensity",
}


@dataclass
class ScenarioResult:
    scenario: str
    label: str
    projected_completion_rate: float
    projected_engagement_rate: float
    projected_viral_score:     float
    projected_retention_risk:  float   # lower is better
    composite_score:           float   # 0–100
    delta_vs_baseline:         float   # composite score change
    confidence:                float
    recommendation: str
    tradeoffs: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario":                    self.scenario,
            "label":                       self.label,
            "projected_completion_rate":   round(self.projected_completion_rate, 4),
            "projected_engagement_rate":   round(self.projected_engagement_rate, 4),
            "projected_viral_score":       round(self.projected_viral_score, 1),
            "projected_retention_risk":    round(self.projected_retention_risk, 3),
            "composite_score":             round(self.composite_score, 1),
            "delta_vs_baseline":           round(self.delta_vs_baseline, 1),
            "confidence":                  round(self.confidence, 3),
            "recommendation":              self.recommendation,
            "tradeoffs":                   self.tradeoffs,
        }


@dataclass
class SimulationResult:
    channel_id: str
    platform: str
    baseline_composite: float
    scenarios: List[ScenarioResult] = field(default_factory=list)
    best_scenario: Optional[str] = None
    overall_confidence: float = 0.0
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":         self.channel_id,
            "platform":           self.platform,
            "baseline_composite": round(self.baseline_composite, 1),
            "scenarios":          [s.to_dict() for s in self.scenarios],
            "best_scenario":      self.best_scenario,
            "overall_confidence": round(self.overall_confidence, 3),
            "explanation":        self.explanation,
        }


# ── Composite scorer ──────────────────────────────────────────────────────────

def _composite(
    completion: float,
    engagement: float,
    viral: float,
    retention_risk: float,
) -> float:
    """Weighted composite score 0–100."""
    score = (
        completion  * 30 * 100 +   # 0–30 pts
        engagement  * 40 * 100 +   # 0–40 pts
        (viral / 100) * 20  +      # 0–20 pts
        (1 - retention_risk) * 10  # 0–10 pts (lower risk = better)
    )
    return min(100.0, max(0.0, score))


def _tradeoffs(scenario: str, impacts: Dict[str, float]) -> List[str]:
    result = []
    if impacts.get("completion_rate", 0) < 0:
        result.append("May reduce video completion rate.")
    if impacts.get("engagement_rate", 0) < 0:
        result.append("May reduce engagement rate.")
    if impacts.get("retention_risk", 0) > 0:
        result.append("Slightly increases audience fatigue risk.")
    if not result:
        result.append("No significant negative tradeoffs expected.")
    return result


def _recommendation(label: str, delta: float) -> str:
    if delta > 5:
        return f"Strongly recommended: {label} is expected to meaningfully improve performance."
    if delta > 1:
        return f"Recommended: {label} shows moderate improvement potential."
    if delta > -1:
        return f"Neutral: {label} may yield marginal gains — low risk, low reward."
    return f"Not recommended: {label} is projected to reduce performance."


# ── Public API ────────────────────────────────────────────────────────────────

def simulate(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    scenarios: Optional[List[str]] = None,
) -> SimulationResult:
    """
    Simulate alternative strategies against the current baseline.
    Returns SimulationResult (pure, no DB writes).
    """
    scenarios = scenarios or SCENARIOS

    # Compute baseline from recent videos
    recent = video_performances[:20] if len(video_performances) > 20 else video_performances
    if not recent:
        return SimulationResult(
            channel_id=channel_id,
            platform=platform,
            baseline_composite=0.0,
            explanation="No performance data available for simulation.",
        )

    def avg(key: str) -> float:
        vals = [p[key] for p in recent if p.get(key) is not None]
        return sum(vals) / len(vals) if vals else 0.0

    base_completion = avg("completion_rate")
    base_engagement = avg("engagement_rate")
    base_viral      = avg("viral_score")
    base_risk       = 1.0 - base_completion  # simple risk proxy

    baseline_score = _composite(base_completion, base_engagement, base_viral, base_risk)

    # Data quality confidence
    n = len(recent)
    data_conf = min(0.85, 0.40 + (n / 30) * 0.45)

    results: List[ScenarioResult] = []
    for sc in scenarios:
        impacts = _SCENARIO_IMPACTS.get(sc, {})
        label   = _SCENARIO_LABELS.get(sc, sc.replace("_", " ").title())

        proj_comp = max(0.0, min(1.0, base_completion * (1 + impacts.get("completion_rate", 0))))
        proj_eng  = max(0.0, min(1.0, base_engagement * (1 + impacts.get("engagement_rate", 0))))
        proj_vir  = max(0.0, min(100.0, base_viral    * (1 + impacts.get("viral_score", 0))))
        proj_risk = max(0.0, min(1.0,  base_risk      * (1 + impacts.get("retention_risk", 0))))

        sc_score = _composite(proj_comp, proj_eng, proj_vir, proj_risk)
        delta    = sc_score - baseline_score

        results.append(ScenarioResult(
            scenario=sc,
            label=label,
            projected_completion_rate=proj_comp,
            projected_engagement_rate=proj_eng,
            projected_viral_score=proj_vir,
            projected_retention_risk=proj_risk,
            composite_score=sc_score,
            delta_vs_baseline=delta,
            confidence=data_conf,
            recommendation=_recommendation(label, delta),
            tradeoffs=_tradeoffs(sc, impacts),
        ))

    results.sort(key=lambda r: r.composite_score, reverse=True)
    best = results[0].scenario if results else None

    result = SimulationResult(
        channel_id=channel_id,
        platform=platform,
        baseline_composite=baseline_score,
        scenarios=results,
        best_scenario=best,
        overall_confidence=data_conf,
        explanation=(
            f"Simulated {len(results)} scenarios against baseline composite score "
            f"{baseline_score:.1f}. Best scenario: {best or 'N/A'} "
            f"(+{results[0].delta_vs_baseline:.1f} pts)." if results else
            "No scenarios simulated."
        ),
    )

    logger.debug(
        "[StrategySimulator] channel=%s scenarios=%d best=%s baseline=%.1f",
        channel_id, len(results), best, baseline_score,
    )
    return result
