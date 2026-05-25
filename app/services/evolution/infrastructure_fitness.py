"""
Infrastructure Fitness Engine — multi-dimensional operational health scorer.

Evaluates overall infrastructure effectiveness across cognitive, orchestration,
consensus, routing, attention, and workflow dimensions. Produces a composite
fitness grade with actionable diagnostics.

Design:
  - Pure function: no DB access
  - Multi-dimensional: 6 independent fitness dimensions
  - Graded output: A/B/C/D/F health grade with threshold definitions
  - Explainable: each dimension score includes derivation
  - Operational integration: consumes live state signals directly
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Fitness thresholds ────────────────────────────────────────────────────────
_GRADE_THRESHOLDS = [
    (0.90, "A"),   # 90%+ = A
    (0.75, "B"),   # 75%+ = B
    (0.60, "C"),   # 60%+ = C
    (0.45, "D"),   # 45%+ = D
]                  # below 0.45 = F

_WEAK_DIMENSION_THRESHOLD   = 0.55
_STRONG_DIMENSION_THRESHOLD = 0.80

# Dimension weights in overall fitness score
_DIMENSION_WEIGHTS: Dict[str, float] = {
    "orchestration": 0.25,
    "consensus":     0.20,
    "routing":       0.15,
    "attention":     0.10,
    "workflow":      0.15,
    "meta_learning": 0.15,
}


@dataclass
class FitnessDimension:
    name:       str
    score:      float
    weight:     float
    is_weak:    bool
    is_strong:  bool
    rationale:  str
    recommendation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name":           self.name,
            "score":          round(self.score, 3),
            "weight":         round(self.weight, 3),
            "is_weak":        self.is_weak,
            "is_strong":      self.is_strong,
            "rationale":      self.rationale,
            "recommendation": self.recommendation,
        }


@dataclass
class FitnessAssessment:
    assessment_id:   str
    channel_id:      str
    platform:        str
    dimensions:      List[FitnessDimension] = field(default_factory=list)
    dimension_scores: Dict[str, float] = field(default_factory=dict)
    overall_fitness: float = 0.0
    health_grade:    str = "C"
    weak_dimensions: List[str] = field(default_factory=list)
    strong_dimensions: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    confidence:      float = 0.0
    explanation:     str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "assessment_id":   self.assessment_id,
            "channel_id":      self.channel_id,
            "platform":        self.platform,
            "dimensions":      [d.to_dict() for d in self.dimensions],
            "dimension_scores": {k: round(v, 3) for k, v in self.dimension_scores.items()},
            "overall_fitness": round(self.overall_fitness, 3),
            "health_grade":    self.health_grade,
            "weak_dimensions": self.weak_dimensions,
            "strong_dimensions": self.strong_dimensions,
            "recommendations": self.recommendations,
            "confidence":      round(self.confidence, 3),
            "explanation":     self.explanation,
        }


# ── Scoring functions ─────────────────────────────────────────────────────────

def _score_orchestration(ctx: Dict[str, Any]) -> tuple[float, str, str]:
    health   = ctx.get("health_score", 1.0)
    overload = ctx.get("overload_detected", False)
    layers   = ctx.get("active_layers_count", 5)
    score    = health * (0.85 if overload else 1.0) * min(layers / 5.0, 1.0)
    rationale = (
        f"health={health:.0%}, overload={'yes' if overload else 'no'}, "
        f"active_layers={layers}."
    )
    rec = ("Resolve overload before expanding layers." if overload and score < 0.65
           else "Orchestration is healthy." if score >= 0.80
           else "Consider activating more layers to improve coverage.")
    return min(score, 1.0), rationale, rec


def _score_consensus(ctx: Dict[str, Any]) -> tuple[float, str, str]:
    conflicts = ctx.get("conflict_count", 0)
    confidence = ctx.get("meta_confidence", 0.60)
    uncertainty = ctx.get("uncertainty_flag", False)
    score = confidence * (1.0 - min(conflicts * 0.08, 0.40)) * (0.80 if uncertainty else 1.0)
    rationale = (
        f"meta_confidence={confidence:.0%}, conflicts={conflicts}, "
        f"uncertainty={'yes' if uncertainty else 'no'}."
    )
    rec = ("Reduce consensus conflicts via weight evolution." if conflicts >= 3
           else "Consensus is stable." if score >= 0.80
           else "Raise consensus confidence through higher-quality input signals.")
    return min(score, 1.0), rationale, rec


def _score_routing(ctx: Dict[str, Any]) -> tuple[float, str, str]:
    active_agents = ctx.get("active_agents_count", 5)
    deduped       = ctx.get("deduped_agents_count", 0)
    overall_conf  = ctx.get("routing_confidence", 0.65)
    penalty       = min(deduped * 0.05, 0.25)
    score         = overall_conf * (1.0 - penalty) * min(active_agents / 6.0, 1.0)
    rationale     = (
        f"active_agents={active_agents}, deduped={deduped}, "
        f"routing_confidence={overall_conf:.0%}."
    )
    rec = ("Too many agent overlaps — review routing deduplication rules." if deduped >= 3
           else "Routing is efficient." if score >= 0.75
           else "Improve agent routing confidence via better context signals.")
    return min(score, 1.0), rationale, rec


def _score_attention(ctx: Dict[str, Any]) -> tuple[float, str, str]:
    noise_ratio   = ctx.get("noise_ratio", 0.0)
    cognitive_load = ctx.get("cognitive_load", 0.0)
    focused_count  = ctx.get("focused_signals_count", 4)
    score = (1.0 - noise_ratio) * (1.0 - cognitive_load * 0.30) * min(focused_count / 6.0, 1.0)
    rationale = (
        f"noise_ratio={noise_ratio:.0%}, cognitive_load={cognitive_load:.0%}, "
        f"focused_signals={focused_count}."
    )
    rec = ("High noise — raise attention threshold." if noise_ratio > 0.50
           else "Attention allocation is sharp." if score >= 0.80
           else "Increase focus signal quality.")
    return min(score, 1.0), rationale, rec


def _score_workflow(ctx: Dict[str, Any]) -> tuple[float, str, str]:
    is_stable   = ctx.get("workflow_is_stable", True)
    mutations   = ctx.get("pending_mutations", 0)
    improvement = ctx.get("workflow_improvement_pct", 0.0)
    score = (0.80 if is_stable else 0.60) + min(improvement * 0.20, 0.20)
    score -= min(mutations * 0.03, 0.15)
    rationale = (
        f"stable={is_stable}, pending_mutations={mutations}, "
        f"improvement_pct={improvement:.0%}."
    )
    rec = ("Apply pending workflow mutations to realize efficiency gains." if mutations > 0
           else "Workflow is optimal." if is_stable and score >= 0.80
           else "Trigger workflow self-organization cycle.")
    return min(max(score, 0.0), 1.0), rationale, rec


def _score_meta_learning(ctx: Dict[str, Any]) -> tuple[float, str, str]:
    learning_progress = ctx.get("learning_progress", 0.0)
    cycles_analyzed   = ctx.get("cycles_analyzed", 0)
    diminishing       = ctx.get("diminishing_returns_detected", False)
    score = learning_progress * (0.85 if diminishing else 1.0) * min(cycles_analyzed / 5.0, 1.0)
    rationale = (
        f"learning_progress={learning_progress:.0%}, cycles={cycles_analyzed}, "
        f"diminishing_returns={'yes' if diminishing else 'no'}."
    )
    rec = ("Explore new optimization strategies — diminishing returns detected." if diminishing
           else "Meta-learning is progressing well." if score >= 0.70
           else "Increase evolution cycle frequency to build learning history.")
    return min(score, 1.0), rationale, rec


def _grade(score: float) -> str:
    for threshold, grade in _GRADE_THRESHOLDS:
        if score >= threshold:
            return grade
    return "F"


# ── Public API ─────────────────────────────────────────────────────────────────

def assess(
    channel_id: str,
    platform: str,
    context: Optional[Dict[str, Any]] = None,
) -> FitnessAssessment:
    """
    Evaluate multi-dimensional infrastructure fitness.
    Returns FitnessAssessment (pure, no DB writes).

    Context keys consumed:
      health_score, overload_detected, active_layers_count,
      conflict_count, meta_confidence, uncertainty_flag,
      active_agents_count, deduped_agents_count, routing_confidence,
      noise_ratio, cognitive_load, focused_signals_count,
      workflow_is_stable, pending_mutations, workflow_improvement_pct,
      learning_progress, cycles_analyzed, diminishing_returns_detected
    """
    assessment_id = str(uuid.uuid4())[:8]
    ctx  = context or {}
    conf = ctx.get("base_confidence", 0.60)

    scorers = {
        "orchestration": _score_orchestration,
        "consensus":     _score_consensus,
        "routing":       _score_routing,
        "attention":     _score_attention,
        "workflow":      _score_workflow,
        "meta_learning": _score_meta_learning,
    }

    dimensions: List[FitnessDimension] = []
    dim_scores: Dict[str, float] = {}
    recs: List[str] = []

    for dim_name, scorer in scorers.items():
        score, rationale, rec = scorer(ctx)
        weight = _DIMENSION_WEIGHTS[dim_name]
        dim_scores[dim_name] = score
        is_weak   = score < _WEAK_DIMENSION_THRESHOLD
        is_strong = score > _STRONG_DIMENSION_THRESHOLD
        dimensions.append(FitnessDimension(
            name=dim_name,
            score=score,
            weight=weight,
            is_weak=is_weak,
            is_strong=is_strong,
            rationale=rationale,
            recommendation=rec,
        ))
        if is_weak:
            recs.append(rec)

    # Weighted overall fitness
    total_w = sum(_DIMENSION_WEIGHTS.values())
    overall = sum(dim_scores[d] * _DIMENSION_WEIGHTS[d] for d in dim_scores) / total_w

    weak   = [d.name for d in dimensions if d.is_weak]
    strong = [d.name for d in dimensions if d.is_strong]
    grade  = _grade(overall)

    logger.debug(
        "[InfrastructureFitness] id=%s channel=%s overall=%.2f grade=%s weak=%d strong=%d",
        assessment_id, channel_id, overall, grade, len(weak), len(strong),
    )

    return FitnessAssessment(
        assessment_id=assessment_id,
        channel_id=channel_id,
        platform=platform,
        dimensions=dimensions,
        dimension_scores=dim_scores,
        overall_fitness=round(overall, 3),
        health_grade=grade,
        weak_dimensions=weak,
        strong_dimensions=strong,
        recommendations=recs or ["Infrastructure is performing well across all dimensions."],
        confidence=round(conf, 3),
        explanation=(
            f"Infrastructure fitness {assessment_id}: "
            f"overall={overall:.0%} (grade {grade}). "
            f"{len(strong)} strong dimension(s), {len(weak)} weak. "
            + (f"Priority: {weak[0]}." if weak else "No critical weaknesses.")
        ),
    )
