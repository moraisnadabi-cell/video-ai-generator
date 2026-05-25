"""
Evolutionary Strategy Engine — long-term strategic approach evolution.

Compares strategic generations, identifies superior coordination patterns,
deprecates underperforming approaches, and produces next-generation strategy mutations.

Design:
  - Pure function: no DB access
  - Generational: tracks strategy evolution across numbered generations
  - Comparative: explicit generation-to-generation fitness comparison
  - Replay-safe: all strategy mutations include rollback info
  - Explainable: every deprecation and promotion includes rationale
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_STRATEGY_MUTATIONS  = 5
_MIN_FITNESS_IMPROVEMENT = 0.05    # promote pattern only if fitness improves ≥ 5%
_MIN_CONFIDENCE_GATE     = 0.40
_MAX_GENERATION_JUMP     = 3       # limit generation advancement per cycle

# Known strategy patterns and their baseline fitness scores
_STRATEGY_PATTERNS: Dict[str, float] = {
    "aggressive_scaling":     0.60,
    "conservative_stabilize": 0.75,
    "viral_momentum":         0.65,
    "retention_focus":        0.70,
    "diversification":        0.55,
    "hook_optimization":      0.72,
    "audience_expansion":     0.58,
    "content_velocity":       0.63,
}


@dataclass
class StrategyMutation:
    mutation_id:         str
    mutation_type:       str        # promote | deprecate | introduce | evolve
    pattern_name:        str
    generation_from:     int
    generation_to:       int
    fitness_delta:       float
    rationale:           str
    rollback_pattern:    str        # pattern to revert to if mutation fails
    safe_to_apply:       bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mutation_id":      self.mutation_id,
            "mutation_type":    self.mutation_type,
            "pattern_name":     self.pattern_name,
            "generation_from":  self.generation_from,
            "generation_to":    self.generation_to,
            "fitness_delta":    round(self.fitness_delta, 3),
            "rationale":        self.rationale,
            "rollback_pattern": self.rollback_pattern,
            "safe_to_apply":    self.safe_to_apply,
        }


@dataclass
class GenerationComparison:
    from_generation: int
    to_generation:   int
    fitness_from:    float
    fitness_to:      float
    fitness_delta:   float
    winner:          str    # "current" | "previous" | "tied"
    key_differences: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "from_generation": self.from_generation,
            "to_generation":   self.to_generation,
            "fitness_from":    round(self.fitness_from, 3),
            "fitness_to":      round(self.fitness_to, 3),
            "fitness_delta":   round(self.fitness_delta, 3),
            "winner":          self.winner,
            "key_differences": self.key_differences,
        }


@dataclass
class EvolutionaryStrategy:
    strategy_id:        str
    channel_id:         str
    platform:           str
    current_generation: int
    next_generation:    int
    mutations:          List[StrategyMutation] = field(default_factory=list)
    comparison:         Optional[GenerationComparison] = None
    superior_patterns:  List[str] = field(default_factory=list)
    deprecated_patterns: List[str] = field(default_factory=list)
    active_patterns:    List[str] = field(default_factory=list)
    fitness_improvement: float = 0.0
    confidence:         float = 0.0
    explanation:        str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "strategy_id":        self.strategy_id,
            "channel_id":         self.channel_id,
            "platform":           self.platform,
            "current_generation": self.current_generation,
            "next_generation":    self.next_generation,
            "mutations":          [m.to_dict() for m in self.mutations],
            "comparison":         self.comparison.to_dict() if self.comparison else None,
            "superior_patterns":  self.superior_patterns,
            "deprecated_patterns": self.deprecated_patterns,
            "active_patterns":    self.active_patterns,
            "fitness_improvement": round(self.fitness_improvement, 3),
            "confidence":         round(self.confidence, 3),
            "explanation":        self.explanation,
        }


# ── Mutation logic ────────────────────────────────────────────────────────────

_mut_counter = 0

def _smid() -> str:
    global _mut_counter
    _mut_counter += 1
    return f"sm_{_mut_counter:04d}"


def _score_pattern(pattern: str, ctx: Dict[str, Any]) -> float:
    """Score a strategy pattern given current context signals."""
    base   = _STRATEGY_PATTERNS.get(pattern, 0.55)
    health = ctx.get("health_score", 1.0)
    urgency = ctx.get("urgency", "low")
    velocity = ctx.get("growth_velocity", "steady")
    viral_p = ctx.get("viral_probability", 0.0)
    risk    = ctx.get("risk_level", "low")

    adjustments: Dict[str, float] = {
        "aggressive_scaling":     (0.15 if velocity == "accelerating" and health > 0.80 else -0.10),
        "conservative_stabilize": (0.15 if risk in ("high", "critical") else -0.05),
        "viral_momentum":         (viral_p * 0.20),
        "retention_focus":        (0.10 if risk in ("high", "critical") else 0.0),
        "diversification":        (0.10 if urgency == "low" and health > 0.80 else -0.08),
        "hook_optimization":      (0.08 if velocity in ("steady", "accelerating") else 0.0),
        "audience_expansion":     (0.10 if urgency == "low" and viral_p < 0.40 else -0.05),
        "content_velocity":       (0.12 if velocity == "accelerating" else 0.0),
    }
    return max(0.0, min(base + adjustments.get(pattern, 0.0), 1.0))


def _build_mutations(
    patterns: List[str],
    scores: Dict[str, float],
    baseline: Dict[str, float],
    generation: int,
    confidence: float,
) -> List[StrategyMutation]:
    mutations: List[StrategyMutation] = []
    next_gen = min(generation + 1, generation + _MAX_GENERATION_JUMP)

    for pattern in patterns:
        score    = scores.get(pattern, 0.55)
        baseline_score = baseline.get(pattern, 0.55)
        delta    = score - baseline_score
        safe     = confidence >= _MIN_CONFIDENCE_GATE

        if delta >= _MIN_FITNESS_IMPROVEMENT:
            mutations.append(StrategyMutation(
                mutation_id=_smid(),
                mutation_type="promote",
                pattern_name=pattern,
                generation_from=generation,
                generation_to=next_gen,
                fitness_delta=delta,
                rationale=(
                    f"{pattern} fitness improved {delta:+.0%} vs baseline {baseline_score:.0%}. "
                    "Promoting to next generation as a superior coordination pattern."
                ),
                rollback_pattern=pattern,
                safe_to_apply=safe,
            ))
        elif delta <= -_MIN_FITNESS_IMPROVEMENT:
            mutations.append(StrategyMutation(
                mutation_id=_smid(),
                mutation_type="deprecate",
                pattern_name=pattern,
                generation_from=generation,
                generation_to=next_gen,
                fitness_delta=delta,
                rationale=(
                    f"{pattern} fitness declined {delta:.0%} vs baseline {baseline_score:.0%}. "
                    "Deprecating from active strategy set."
                ),
                rollback_pattern=pattern,
                safe_to_apply=safe,
            ))

    return mutations[:_MAX_STRATEGY_MUTATIONS]


# ── Public API ─────────────────────────────────────────────────────────────────

def evolve(
    channel_id: str,
    platform: str,
    current_generation: int = 1,
    active_patterns: Optional[List[str]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> EvolutionaryStrategy:
    """
    Evolve strategy patterns to next generation.
    Returns EvolutionaryStrategy (pure, no DB writes).

    Args:
        current_generation: current strategy generation number
        active_patterns:    currently active strategy patterns
    """
    strategy_id  = str(uuid.uuid4())[:8]
    ctx          = context or {}
    conf         = ctx.get("base_confidence", 0.60)
    patterns     = active_patterns or list(_STRATEGY_PATTERNS.keys())
    next_gen     = min(current_generation + 1, current_generation + _MAX_GENERATION_JUMP)

    # Score each pattern under current context
    scores   = {p: _score_pattern(p, ctx) for p in patterns}
    baseline = _STRATEGY_PATTERNS

    mutations = _build_mutations(patterns, scores, baseline, current_generation, conf)
    promoted   = [m.pattern_name for m in mutations if m.mutation_type == "promote" and m.safe_to_apply]
    deprecated = [m.pattern_name for m in mutations if m.mutation_type == "deprecate" and m.safe_to_apply]

    # Active patterns for next generation
    next_patterns = [p for p in patterns if p not in deprecated]

    # Fitness comparison
    current_fitness  = sum(baseline.get(p, 0.55) for p in patterns) / max(len(patterns), 1)
    proposed_fitness = sum(scores.get(p, 0.55) for p in next_patterns) / max(len(next_patterns), 1)
    fitness_delta    = proposed_fitness - current_fitness

    comparison = GenerationComparison(
        from_generation=current_generation,
        to_generation=next_gen,
        fitness_from=round(current_fitness, 3),
        fitness_to=round(proposed_fitness, 3),
        fitness_delta=round(fitness_delta, 3),
        winner="current" if proposed_fitness > current_fitness else (
            "previous" if current_fitness > proposed_fitness else "tied"
        ),
        key_differences=[
            f"Promoted: {', '.join(promoted)}" if promoted else "No promotions",
            f"Deprecated: {', '.join(deprecated)}" if deprecated else "No deprecations",
        ],
    )

    logger.debug(
        "[EvolutionaryStrategy] id=%s channel=%s gen=%d→%d promoted=%d deprecated=%d fitness_delta=%.2f",
        strategy_id, channel_id, current_generation, next_gen,
        len(promoted), len(deprecated), fitness_delta,
    )

    return EvolutionaryStrategy(
        strategy_id=strategy_id,
        channel_id=channel_id,
        platform=platform,
        current_generation=current_generation,
        next_generation=next_gen,
        mutations=mutations,
        comparison=comparison,
        superior_patterns=promoted,
        deprecated_patterns=deprecated,
        active_patterns=next_patterns,
        fitness_improvement=round(fitness_delta, 3),
        confidence=round(conf, 3),
        explanation=(
            f"Evolutionary strategy {strategy_id}: generation {current_generation}→{next_gen}. "
            f"{len(promoted)} pattern(s) promoted, {len(deprecated)} deprecated. "
            f"Fitness delta: {fitness_delta:+.0%}. "
            f"Active patterns: {len(next_patterns)}."
        ),
    )
