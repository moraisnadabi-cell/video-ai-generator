"""
Scenario Modeling Engine — pure service.

Builds strategic branching scenarios (optimistic / base / conservative)
and estimates scaling and diversification potential.

Design:
  - Pure function: no DB access
  - Three deterministic branches from the same baseline
  - Explainable scenario outputs
  - Anti-overconfidence: confidence decays with distance from baseline
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_MIN_VIDEOS = 5


@dataclass
class ScenarioBranch:
    name: str               # optimistic | base | conservative
    label: str
    horizon_videos: int
    projected_viral_score:     float
    projected_completion_rate: float
    projected_engagement_rate: float
    growth_multiplier: float    # relative to current baseline
    confidence: float
    key_assumptions: List[str]
    risks: List[str]
    strategic_score: float      # 0–100

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name":                        self.name,
            "label":                       self.label,
            "horizon_videos":              self.horizon_videos,
            "projected_viral_score":       round(self.projected_viral_score, 1),
            "projected_completion_rate":   round(self.projected_completion_rate, 4),
            "projected_engagement_rate":   round(self.projected_engagement_rate, 4),
            "growth_multiplier":           round(self.growth_multiplier, 2),
            "confidence":                  round(self.confidence, 3),
            "key_assumptions":             self.key_assumptions,
            "risks":                       self.risks,
            "strategic_score":             round(self.strategic_score, 1),
        }


@dataclass
class ScenarioModel:
    channel_id: str
    platform: str
    branches: List[ScenarioBranch] = field(default_factory=list)
    recommended_branch: Optional[str] = None
    scaling_potential: str = "unknown"   # low | moderate | high | exceptional
    diversification_score: float = 0.0  # 0–1
    overall_confidence: float = 0.0
    data_quality: str = "insufficient"
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":           self.channel_id,
            "platform":             self.platform,
            "branches":             [b.to_dict() for b in self.branches],
            "recommended_branch":   self.recommended_branch,
            "scaling_potential":    self.scaling_potential,
            "diversification_score": round(self.diversification_score, 3),
            "overall_confidence":   round(self.overall_confidence, 3),
            "data_quality":         self.data_quality,
            "explanation":          self.explanation,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _strategic_score(viral: float, completion: float, engagement: float) -> float:
    return min(100.0, (viral / 100) * 35 + completion * 35 * 100 + engagement * 30 * 100)


def _scaling_potential(viral: float, growth_mult: float) -> str:
    if viral >= 80 and growth_mult >= 1.5:
        return "exceptional"
    if viral >= 65 or growth_mult >= 1.25:
        return "high"
    if viral >= 50 or growth_mult >= 1.05:
        return "moderate"
    return "low"


# ── Public API ────────────────────────────────────────────────────────────────

def model(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    horizon: int = 15,
) -> ScenarioModel:
    """
    Build three strategic scenario branches for the channel.
    Performances sorted newest-first.
    Returns ScenarioModel (pure, no DB writes).
    """
    n = len(video_performances)

    if n < _MIN_VIDEOS:
        return ScenarioModel(
            channel_id=channel_id,
            platform=platform,
            data_quality="insufficient",
            explanation=f"Need at least {_MIN_VIDEOS} videos, have {n}.",
        )

    quality = "low" if n < 10 else ("medium" if n < 20 else "high")
    base_conf = {"low": 0.40, "medium": 0.60, "high": 0.75}.get(quality, 0.50)

    recent = video_performances[:min(n, 20)]

    def avg(key: str) -> float:
        vals = [p[key] for p in recent if p.get(key) is not None]
        return _mean(vals)

    b_viral = avg("viral_score")
    b_comp  = avg("completion_rate")
    b_eng   = avg("engagement_rate")
    b_score = _strategic_score(b_viral, b_comp, b_eng)

    # Branch multipliers relative to baseline
    branch_params = {
        "optimistic": {
            "viral_mult":    1.30,
            "comp_mult":     1.20,
            "eng_mult":      1.25,
            "growth_mult":   1.50,
            "conf_penalty":  0.15,
            "label":         "Optimistic (Full Execution)",
            "assumptions": [
                "Hook rotation is executed consistently.",
                "Top-performing structures are replicated and improved.",
                "Posting frequency is maintained or increased.",
            ],
            "risks": [
                "Requires sustained creative investment.",
                "Assumes no significant platform algorithm shifts.",
            ],
        },
        "base": {
            "viral_mult":    1.05,
            "comp_mult":     1.02,
            "eng_mult":      1.03,
            "growth_mult":   1.10,
            "conf_penalty":  0.05,
            "label":         "Base Case (Current Trajectory)",
            "assumptions": [
                "Current content quality and posting frequency maintained.",
                "Minor incremental optimizations applied.",
            ],
            "risks": [
                "Audience fatigue may accelerate if strategy doesn't evolve.",
                "Platform changes could reduce baseline performance.",
            ],
        },
        "conservative": {
            "viral_mult":    0.85,
            "comp_mult":     0.90,
            "eng_mult":      0.88,
            "growth_mult":   0.85,
            "conf_penalty":  0.10,
            "label":         "Conservative (Downside Scenario)",
            "assumptions": [
                "Performance decline continues at current pace.",
                "No major optimizations implemented.",
            ],
            "risks": [
                "Continued saturation without intervention.",
                "Engagement recovery becomes increasingly difficult.",
            ],
        },
    }

    branches: List[ScenarioBranch] = []
    for name, params in branch_params.items():
        proj_viral = min(100.0, max(0.0, b_viral * params["viral_mult"]))
        proj_comp  = min(1.0,   max(0.0, b_comp  * params["comp_mult"]))
        proj_eng   = min(1.0,   max(0.0, b_eng   * params["eng_mult"]))
        conf       = round(max(0.10, base_conf - params["conf_penalty"]), 3)
        score      = _strategic_score(proj_viral, proj_comp, proj_eng)

        branches.append(ScenarioBranch(
            name=name,
            label=params["label"],
            horizon_videos=horizon,
            projected_viral_score=proj_viral,
            projected_completion_rate=proj_comp,
            projected_engagement_rate=proj_eng,
            growth_multiplier=params["growth_mult"],
            confidence=conf,
            key_assumptions=params["assumptions"],
            risks=params["risks"],
            strategic_score=score,
        ))

    # Recommended = highest confidence × score for non-conservative paths
    rec = max(
        (b for b in branches if b.name != "conservative"),
        key=lambda b: b.strategic_score * b.confidence,
        default=branches[1],
    )

    opt_branch = next(b for b in branches if b.name == "optimistic")
    div_score  = min(1.0, (b_viral / 100) * 0.4 + b_comp * 0.35 + b_eng * 0.25)
    scaling    = _scaling_potential(opt_branch.projected_viral_score, opt_branch.growth_multiplier)

    sm = ScenarioModel(
        channel_id=channel_id,
        platform=platform,
        branches=branches,
        recommended_branch=rec.name,
        scaling_potential=scaling,
        diversification_score=round(div_score, 3),
        overall_confidence=round(base_conf, 3),
        data_quality=quality,
        explanation=(
            f"3-branch scenario model for {n} videos ({quality} quality). "
            f"Recommended path: {rec.label}. "
            f"Scaling potential: {scaling}. "
            f"Diversification score: {div_score:.0%}."
        ),
    )

    logger.debug(
        "[ScenarioModeler] channel=%s branches=%d recommended=%s scaling=%s",
        channel_id, len(branches), rec.name, scaling,
    )
    return sm
