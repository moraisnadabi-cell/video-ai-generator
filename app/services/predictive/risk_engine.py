"""
Risk Engine — pure service.

Estimates performance collapse risk, audience churn risk,
and dangerous optimization patterns from historical data.

Design:
  - Pure function: no DB access
  - Risk severity scoring with explainable warnings
  - Conservative thresholds to avoid false positives
  - Proactive detection before collapse occurs
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MIN_VIDEOS = 6


@dataclass
class RiskFactor:
    risk_type: str      # collapse_risk | churn_risk | retention_instability | optimization_danger
    severity: str       # low | medium | high | critical
    probability: float  # 0.0–1.0 estimated probability
    confidence: float
    description: str
    mitigation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "risk_type":   self.risk_type,
            "severity":    self.severity,
            "probability": round(self.probability, 3),
            "confidence":  round(self.confidence, 3),
            "description": self.description,
            "mitigation":  self.mitigation,
        }


@dataclass
class RiskAssessment:
    channel_id: str
    platform: str
    risk_factors: List[RiskFactor] = field(default_factory=list)
    overall_risk_level: str = "low"      # low | medium | high | critical
    collapse_probability: float = 0.0
    churn_probability: float = 0.0
    instability_score: float = 0.0      # 0–1
    confidence: float = 0.0
    data_quality: str = "insufficient"
    immediate_actions: List[str] = field(default_factory=list)
    explanation: str = ""

    def critical_risks(self) -> List[RiskFactor]:
        return [r for r in self.risk_factors if r.severity in ("critical", "high")]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":           self.channel_id,
            "platform":             self.platform,
            "risk_factors":         [r.to_dict() for r in self.risk_factors],
            "critical_risks":       [r.to_dict() for r in self.critical_risks()],
            "overall_risk_level":   self.overall_risk_level,
            "collapse_probability": round(self.collapse_probability, 3),
            "churn_probability":    round(self.churn_probability, 3),
            "instability_score":    round(self.instability_score, 3),
            "confidence":           round(self.confidence, 3),
            "data_quality":         self.data_quality,
            "immediate_actions":    self.immediate_actions,
            "explanation":          self.explanation,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _std(vals: List[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = _mean(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))


def _cv(vals: List[float]) -> float:
    """Coefficient of variation — measures instability."""
    m = _mean(vals)
    return _std(vals) / m if m != 0 else 0.0


def _recent_trend(vals: List[float], window: int = 5) -> float:
    """Relative change in last `window` items vs previous `window`."""
    if len(vals) < window * 2:
        return 0.0
    recent   = vals[:window]
    baseline = vals[window:window * 2]
    b = _mean(baseline)
    r = _mean(recent)
    if b == 0:
        return 0.0
    return (r - b) / b


def _severity_from_prob(p: float) -> str:
    if p >= 0.65:
        return "critical"
    if p >= 0.40:
        return "high"
    if p >= 0.20:
        return "medium"
    return "low"


def _overall_level(factors: List[RiskFactor]) -> str:
    if any(f.severity == "critical" for f in factors):
        return "critical"
    if sum(1 for f in factors if f.severity == "high") >= 2:
        return "high"
    if any(f.severity == "high" for f in factors):
        return "high"
    if any(f.severity == "medium" for f in factors):
        return "medium"
    return "low"


# ── Public API ────────────────────────────────────────────────────────────────

def assess(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
) -> RiskAssessment:
    """
    Assess performance and audience risk for a channel.
    Performances sorted newest-first.
    Returns RiskAssessment (pure, no DB writes).
    """
    n = len(video_performances)

    if n < _MIN_VIDEOS:
        return RiskAssessment(
            channel_id=channel_id,
            platform=platform,
            data_quality="insufficient",
            explanation=f"Need at least {_MIN_VIDEOS} videos, have {n}.",
        )

    quality = "low" if n < 10 else ("medium" if n < 20 else "high")
    base_conf = {"low": 0.45, "medium": 0.65, "high": 0.82}.get(quality, 0.50)

    def vals(key: str) -> List[float]:
        return [p[key] for p in video_performances if p.get(key) is not None]

    factors: List[RiskFactor] = []
    immediate: List[str] = []

    comp_vals = vals("completion_rate")
    eng_vals  = vals("engagement_rate")
    vir_vals  = vals("viral_score")

    # ── Performance collapse risk ─────────────────────────────────────────────
    if len(comp_vals) >= _MIN_VIDEOS:
        comp_trend  = _recent_trend(comp_vals)
        comp_cv     = _cv(comp_vals)
        collapse_p  = min(1.0, max(0.0,
            (-comp_trend * 1.5 if comp_trend < 0 else 0.0) +
            (comp_cv * 0.3)
        ))
        if collapse_p > 0.10:
            sev = _severity_from_prob(collapse_p)
            factors.append(RiskFactor(
                risk_type="collapse_risk",
                severity=sev,
                probability=collapse_p,
                confidence=base_conf,
                description=(
                    f"Completion rate declining {abs(comp_trend):.1%} "
                    f"with variability CV={comp_cv:.2f}. "
                    f"Estimated collapse probability: {collapse_p:.0%}."
                ),
                mitigation=(
                    "Rotate hook style and tighten pacing. "
                    "Avoid structural repetition in next 3 videos."
                ),
            ))
            if sev in ("critical", "high"):
                immediate.append("Immediately diversify hook and structure.")

    # ── Churn risk ────────────────────────────────────────────────────────────
    if len(eng_vals) >= _MIN_VIDEOS:
        eng_trend = _recent_trend(eng_vals)
        eng_cv    = _cv(eng_vals)
        churn_p   = min(1.0, max(0.0,
            (-eng_trend * 1.2 if eng_trend < 0 else 0.0) +
            (eng_cv * 0.25)
        ))
        if churn_p > 0.10:
            sev = _severity_from_prob(churn_p)
            factors.append(RiskFactor(
                risk_type="churn_risk",
                severity=sev,
                probability=churn_p,
                confidence=base_conf,
                description=(
                    f"Engagement declining {abs(eng_trend):.1%}. "
                    f"Audience churn probability: {churn_p:.0%}."
                ),
                mitigation=(
                    "Introduce new CTA experiment. "
                    "Test different emotional register in next content batch."
                ),
            ))
            if sev in ("critical", "high"):
                immediate.append("Run engagement recovery experiment immediately.")

    # ── Retention instability ─────────────────────────────────────────────────
    if len(comp_vals) >= _MIN_VIDEOS:
        cv = _cv(comp_vals)
        if cv > 0.20:
            prob = min(1.0, cv * 1.8)
            sev  = _severity_from_prob(prob)
            factors.append(RiskFactor(
                risk_type="retention_instability",
                severity=sev,
                probability=prob,
                confidence=min(base_conf, 0.70),
                description=(
                    f"Completion rate coefficient of variation CV={cv:.2f} "
                    f"indicates high unpredictability between videos."
                ),
                mitigation=(
                    "Standardize content structure to reduce performance variance. "
                    "Avoid dramatic format changes between consecutive videos."
                ),
            ))

    # ── Dangerous optimization pattern (over-optimizing viral score) ──────────
    if len(vir_vals) >= _MIN_VIDEOS and len(comp_vals) >= _MIN_VIDEOS:
        vir_mean  = _mean(vir_vals)
        comp_mean = _mean(comp_vals)
        # High viral score but low completion is a dangerous signal — audience clicking
        # but not staying means the hook is misleading
        if vir_mean > 65 and comp_mean < 0.40:
            prob = min(0.85, (vir_mean - 65) / 35 * 0.7 + (0.40 - comp_mean) * 1.5)
            factors.append(RiskFactor(
                risk_type="optimization_danger",
                severity=_severity_from_prob(prob),
                probability=prob,
                confidence=base_conf,
                description=(
                    f"High viral score ({vir_mean:.0f}) but low completion rate "
                    f"({comp_mean:.1%}) — hook may be over-promising vs content delivery."
                ),
                mitigation=(
                    "Align hook promise with content substance. "
                    "Reduce clickbait elements or improve content depth."
                ),
            ))
            immediate.append("Audit hook-content alignment — over-promising hook detected.")

    overall  = _overall_level(factors)
    col_p    = next((f.probability for f in factors if f.risk_type == "collapse_risk"), 0.0)
    churn_p  = next((f.probability for f in factors if f.risk_type == "churn_risk"), 0.0)
    instab   = next((f.probability for f in factors if f.risk_type == "retention_instability"), 0.0)

    result = RiskAssessment(
        channel_id=channel_id,
        platform=platform,
        risk_factors=factors,
        overall_risk_level=overall,
        collapse_probability=col_p,
        churn_probability=churn_p,
        instability_score=instab,
        confidence=round(base_conf, 3),
        data_quality=quality,
        immediate_actions=immediate,
        explanation=(
            f"Risk assessment based on {n} videos ({quality} quality). "
            f"Overall risk: {overall}. "
            f"Collapse prob: {col_p:.0%}, churn prob: {churn_p:.0%}."
        ),
    )

    logger.debug(
        "[RiskEngine] channel=%s risk=%s factors=%d collapse=%.2f churn=%.2f",
        channel_id, overall, len(factors), col_p, churn_p,
    )
    return result
