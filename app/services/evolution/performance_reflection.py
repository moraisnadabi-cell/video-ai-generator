"""
Performance Reflection Engine — historical pattern analysis and learning assessment.

Analyzes success/failure patterns across optimization cycles, identifies recurring
mistakes, estimates infrastructure learning progress, and detects diminishing returns.

Design:
  - Pure function: no DB access
  - Confidence-aware: low-data situations are flagged
  - Explainable: every insight includes derivation rationale
  - Strategic summaries: actionable conclusions per reflection cycle
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MIN_CYCLES_FOR_REFLECTION = 2      # need at least 2 data points
_DIMINISHING_RETURN_THRESHOLD = 0.03  # improvement < 3% → diminishing returns
_RECURRING_MISTAKE_MIN_FREQ = 2     # pattern must recur ≥ N times to be flagged
_MIN_CONFIDENCE_GATE = 0.35


@dataclass
class ReflectionInsight:
    insight_id:   str
    category:     str        # success | failure | mistake | learning | warning
    title:        str
    description:  str
    frequency:    int        # how many cycles this pattern appeared
    confidence:   float
    action:       str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "insight_id":  self.insight_id,
            "category":    self.category,
            "title":       self.title,
            "description": self.description,
            "frequency":   self.frequency,
            "confidence":  round(self.confidence, 3),
            "action":      self.action,
        }


@dataclass
class PerformanceReflection:
    reflection_id:              str
    channel_id:                 str
    platform:                   str
    insights:                   List[ReflectionInsight] = field(default_factory=list)
    success_patterns:           List[str] = field(default_factory=list)
    failure_patterns:           List[str] = field(default_factory=list)
    recurring_mistakes:         List[str] = field(default_factory=list)
    learning_progress:          float = 0.0     # 0–1 estimated infra learning
    diminishing_returns_detected: bool = False
    cycles_analyzed:            int = 0
    confidence:                 float = 0.0
    strategic_summary:          str = ""
    explanation:                str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "reflection_id":               self.reflection_id,
            "channel_id":                  self.channel_id,
            "platform":                    self.platform,
            "insights":                    [i.to_dict() for i in self.insights],
            "success_patterns":            self.success_patterns,
            "failure_patterns":            self.failure_patterns,
            "recurring_mistakes":          self.recurring_mistakes,
            "learning_progress":           round(self.learning_progress, 3),
            "diminishing_returns_detected": self.diminishing_returns_detected,
            "cycles_analyzed":             self.cycles_analyzed,
            "confidence":                  round(self.confidence, 3),
            "strategic_summary":           self.strategic_summary,
            "explanation":                 self.explanation,
        }


# ── Pattern analysis ──────────────────────────────────────────────────────────

_insight_counter = 0

def _iid() -> str:
    global _insight_counter
    _insight_counter += 1
    return f"ri_{_insight_counter:04d}"


def _analyze_cycle_history(
    cycle_history: List[Dict[str, Any]],
    confidence: float,
) -> List[ReflectionInsight]:
    """Derive insights from a sequence of evolution cycle records."""
    insights: List[ReflectionInsight] = []

    if len(cycle_history) < _MIN_CYCLES_FOR_REFLECTION:
        return insights

    # Count weak/strong system occurrences across cycles
    weak_counts: Dict[str, int] = {}
    strong_counts: Dict[str, int] = {}
    conflict_counts: List[int] = []
    fitness_scores: List[float] = []

    for cycle in cycle_history:
        for sys in cycle.get("weak_systems", []):
            weak_counts[sys] = weak_counts.get(sys, 0) + 1
        for sys in cycle.get("strong_systems", []):
            strong_counts[sys] = strong_counts.get(sys, 0) + 1
        conflict_counts.append(cycle.get("conflict_count", 0))
        fitness_scores.append(cycle.get("overall_fitness", 0.5))

    # Recurring weak systems = mistakes
    for sys, freq in weak_counts.items():
        if freq >= _RECURRING_MISTAKE_MIN_FREQ:
            insights.append(ReflectionInsight(
                insight_id=_iid(),
                category="mistake",
                title=f"Recurring underperformance: {sys}",
                description=(
                    f"{sys} was flagged as weak in {freq}/{len(cycle_history)} cycles. "
                    "This is a recurring coordination bottleneck."
                ),
                frequency=freq,
                confidence=min(confidence + freq * 0.05, 0.90),
                action=f"Investigate {sys} inputs and weight allocation. Consider structural recalibration.",
            ))

    # Consistently strong systems = successes
    for sys, freq in strong_counts.items():
        if freq >= _RECURRING_MISTAKE_MIN_FREQ:
            insights.append(ReflectionInsight(
                insight_id=_iid(),
                category="success",
                title=f"Consistent strength: {sys}",
                description=(
                    f"{sys} performed above threshold in {freq}/{len(cycle_history)} cycles. "
                    "Reliable coordination layer."
                ),
                frequency=freq,
                confidence=min(confidence + freq * 0.04, 0.88),
                action=f"Maintain {sys} weight allocation. Use as anchor in conflict resolution.",
            ))

    # Escalating conflicts
    if len(conflict_counts) >= 2 and conflict_counts[-1] > conflict_counts[0] * 1.5:
        insights.append(ReflectionInsight(
            insight_id=_iid(),
            category="warning",
            title="Escalating consensus conflicts",
            description=(
                f"Conflict count grew from {conflict_counts[0]} to {conflict_counts[-1]} "
                f"over {len(cycle_history)} cycles."
            ),
            frequency=len(cycle_history),
            confidence=min(confidence + 0.10, 0.85),
            action="Trigger consensus evolution with conflict-suppression weighting.",
        ))

    # Improving fitness
    if len(fitness_scores) >= 2 and fitness_scores[-1] > fitness_scores[0]:
        delta = fitness_scores[-1] - fitness_scores[0]
        insights.append(ReflectionInsight(
            insight_id=_iid(),
            category="learning",
            title="Infrastructure fitness improving",
            description=(
                f"Overall fitness improved {delta:+.0%} over {len(cycle_history)} cycles."
            ),
            frequency=len(cycle_history),
            confidence=min(confidence + delta * 0.20, 0.85),
            action="Continue current evolution strategy. No corrective action needed.",
        ))

    return insights


def _estimate_learning_progress(
    cycle_history: List[Dict[str, Any]],
    confidence: float,
) -> float:
    """Estimate 0–1 learning progress from fitness trend."""
    if not cycle_history:
        return 0.0
    scores = [c.get("overall_fitness", 0.5) for c in cycle_history]
    if len(scores) < 2:
        return scores[0] * confidence
    trend = (scores[-1] - scores[0]) / max(len(scores) - 1, 1)
    progress = min(scores[-1] + trend * 0.5, 1.0)
    return max(0.0, round(progress * confidence, 3))


def _detect_diminishing_returns(cycle_history: List[Dict[str, Any]]) -> bool:
    """True if fitness improvements are flattening below threshold."""
    if len(cycle_history) < 3:
        return False
    scores = [c.get("overall_fitness", 0.5) for c in cycle_history[-3:]]
    improvements = [scores[i + 1] - scores[i] for i in range(len(scores) - 1)]
    return all(imp < _DIMINISHING_RETURN_THRESHOLD for imp in improvements)


# ── Public API ─────────────────────────────────────────────────────────────────

def reflect(
    channel_id: str,
    platform: str,
    cycle_history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> PerformanceReflection:
    """
    Analyze historical cycle records and produce a performance reflection.
    Returns PerformanceReflection (pure, no DB writes).

    Each cycle_history entry: {weak_systems, strong_systems, conflict_count,
                               overall_fitness, applied_mutations}
    """
    reflection_id = str(uuid.uuid4())[:8]
    ctx     = context or {}
    conf    = ctx.get("base_confidence", 0.60)
    history = cycle_history or []

    insights = _analyze_cycle_history(history, conf)
    learning = _estimate_learning_progress(history, conf)
    diminishing = _detect_diminishing_returns(history)

    success_patterns = [i.title for i in insights if i.category == "success"]
    failure_patterns  = [i.title for i in insights if i.category in ("failure", "warning")]
    mistakes          = [i.title for i in insights if i.category == "mistake"]

    # Strategic summary
    if not history:
        summary = "No cycle history available. Baseline reflection — run more evolution cycles."
    elif diminishing:
        summary = (
            f"Diminishing returns detected after {len(history)} cycles. "
            "Consider exploring new optimization strategies or resting the evolution engine."
        )
    elif learning > 0.75:
        summary = (
            f"Infrastructure learning is strong ({learning:.0%}). "
            "Current optimization pathways are effective — continue and monitor."
        )
    elif mistakes:
        summary = (
            f"{len(mistakes)} recurring mistake(s) detected. "
            "Prioritize recalibration of underperforming systems before scaling."
        )
    else:
        summary = (
            f"Steady learning progress ({learning:.0%}) across {len(history)} cycles. "
            "No critical failure patterns detected."
        )

    logger.debug(
        "[PerformanceReflection] id=%s channel=%s cycles=%d insights=%d learning=%.2f",
        reflection_id, channel_id, len(history), len(insights), learning,
    )

    return PerformanceReflection(
        reflection_id=reflection_id,
        channel_id=channel_id,
        platform=platform,
        insights=insights,
        success_patterns=success_patterns,
        failure_patterns=failure_patterns,
        recurring_mistakes=mistakes,
        learning_progress=learning,
        diminishing_returns_detected=diminishing,
        cycles_analyzed=len(history),
        confidence=round(conf, 3),
        strategic_summary=summary,
        explanation=(
            f"Performance reflection {reflection_id}: "
            f"{len(history)} cycle(s) analyzed, {len(insights)} insight(s) derived. "
            f"Learning progress: {learning:.0%}. "
            + ("Diminishing returns detected. " if diminishing else "")
            + f"{len(mistakes)} recurring mistake(s)."
        ),
    )
