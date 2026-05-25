"""
Emergent Coordination Engine — cross-system pattern and synergy detector.

Identifies patterns that emerge from the interaction of multiple intelligence
layers — patterns that no single layer would detect alone.

Design:
  - Pure function: no DB access
  - Cross-system: reasons about outputs from 3+ layers simultaneously
  - Synergy detection: finds combinations that amplify each other
  - Conflict awareness: detects when layers give contradictory signals
  - Explainable: every emergent pattern includes a derivation rationale
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MIN_PATTERN_CONFIDENCE = 0.40
_MAX_EMERGENT_PATTERNS  = 10
_SYNERGY_THRESHOLD      = 0.65    # combined score above this = synergy
_CONFLICT_THRESHOLD     = 0.40    # divergence above this = conflict


class PatternType:
    SYNERGY       = "synergy"
    CONFLICT      = "conflict"
    AMPLIFICATION = "amplification"
    SUPPRESSION   = "suppression"
    OPPORTUNITY   = "opportunity"
    WARNING       = "warning"


@dataclass
class EmergentPattern:
    pattern_id:      str
    pattern_type:    str
    involved_layers: List[str]
    title:           str
    description:     str
    confidence:      float
    leverage:        float         # estimated strategic impact (0–1)
    action:          str
    derivation:      str           # how this pattern was detected

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pattern_id":      self.pattern_id,
            "pattern_type":    self.pattern_type,
            "involved_layers": self.involved_layers,
            "title":           self.title,
            "description":     self.description,
            "confidence":      round(self.confidence, 3),
            "leverage":        round(self.leverage, 3),
            "action":          self.action,
            "derivation":      self.derivation,
        }


@dataclass
class EmergentCoordination:
    channel_id:        str
    platform:          str
    patterns:          List[EmergentPattern] = field(default_factory=list)
    synergies:         List[EmergentPattern] = field(default_factory=list)
    conflicts:         List[EmergentPattern] = field(default_factory=list)
    top_pattern_id:    Optional[str] = None
    overall_coherence: float = 0.0    # 0 = max conflict, 1 = max synergy
    opportunity_score: float = 0.0
    explanation:       str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":        self.channel_id,
            "platform":          self.platform,
            "patterns":          [p.to_dict() for p in self.patterns],
            "synergies":         [p.to_dict() for p in self.synergies],
            "conflicts":         [p.to_dict() for p in self.conflicts],
            "top_pattern_id":    self.top_pattern_id,
            "overall_coherence": round(self.overall_coherence, 3),
            "opportunity_score": round(self.opportunity_score, 3),
            "explanation":       self.explanation,
        }


# ── Pattern detectors ─────────────────────────────────────────────────────────

_pattern_counter = 0

def _pid() -> str:
    global _pattern_counter
    _pattern_counter += 1
    return f"ep_{_pattern_counter:04d}"


def _detect_patterns(ctx: Dict[str, Any], base_conf: float) -> List[EmergentPattern]:
    patterns: List[EmergentPattern] = []

    viral_p    = ctx.get("viral_probability", 0.0)
    risk       = ctx.get("risk_level", "low")
    velocity   = ctx.get("growth_velocity", "steady")
    health     = ctx.get("health_score", 1.0)
    urgency    = ctx.get("urgency", "low")
    saturation = ctx.get("saturation_level", "none")
    strategy_urgency = ctx.get("strategy_urgency", "low")
    op_urgency       = ctx.get("operational_urgency", "low")

    # ── Synergy: viral momentum + accelerating growth + healthy operations
    if viral_p > 0.55 and velocity == "accelerating" and health > 0.75:
        patterns.append(EmergentPattern(
            pattern_id=_pid(),
            pattern_type=PatternType.SYNERGY,
            involved_layers=["predictive_forecast", "realtime_cognitive", "operations_queue"],
            title="Viral × Momentum × Operational Capacity Synergy",
            description=(
                "High viral probability, accelerating growth, and healthy operational capacity "
                "create a rare compounding window. All three signals reinforce each other."
            ),
            confidence=min(base_conf + viral_p * 0.10, 0.90),
            leverage=0.85,
            action="Prioritize content velocity and hook experimentation immediately. "
                   "Capitalize within 72 hours before momentum decays.",
            derivation=(
                f"viral_probability={viral_p:.0%} > 0.55 AND velocity=accelerating "
                f"AND health_score={health:.0%} > 0.75."
            ),
        ))

    # ── Conflict: high strategy urgency + operational overload
    if strategy_urgency in ("high", "critical") and op_urgency in ("high", "critical"):
        patterns.append(EmergentPattern(
            pattern_id=_pid(),
            pattern_type=PatternType.CONFLICT,
            involved_layers=["strategy_planning", "operations_queue"],
            title="Strategic Urgency vs Operational Overload Conflict",
            description=(
                "Strategy layer signals high urgency to execute, but operations layer is "
                "overloaded. Simultaneous execution risks cascading failure."
            ),
            confidence=min(base_conf + 0.10, 0.85),
            leverage=0.70,
            action="Resolve operational backlog first. Delay strategic execution by 1 cycle "
                   "to avoid cascading queue overflow.",
            derivation=(
                f"strategy_urgency={strategy_urgency} AND operational_urgency={op_urgency}."
            ),
        ))

    # ── Amplification: retention risk + saturation → hook rotation amplifies both
    if risk in ("high", "critical") and saturation in ("moderate", "high", "critical"):
        patterns.append(EmergentPattern(
            pattern_id=_pid(),
            pattern_type=PatternType.AMPLIFICATION,
            involved_layers=["realtime_cognitive", "predictive_forecast", "strategy_planning"],
            title="Retention Risk × Saturation: Hook Rotation Amplifier",
            description=(
                "Both retention risk and hook saturation are elevated. A hook rotation "
                "campaign addresses both simultaneously — amplifying ROI vs single-axis fix."
            ),
            confidence=min(base_conf + 0.08, 0.88),
            leverage=0.80,
            action="Launch hook rotation campaign immediately. Targets retention recovery "
                   "AND freshness simultaneously.",
            derivation=(
                f"risk_level={risk} in (high, critical) AND saturation={saturation} "
                f"in (moderate, high, critical)."
            ),
        ))

    # ── Suppression: declining velocity + low viral + operational health warning
    if velocity in ("decelerating", "stalled") and viral_p < 0.30 and health < 0.65:
        patterns.append(EmergentPattern(
            pattern_id=_pid(),
            pattern_type=PatternType.SUPPRESSION,
            involved_layers=["predictive_forecast", "realtime_cognitive", "operations_queue"],
            title="Triple Suppression Signal — Stabilize Before Scaling",
            description=(
                "Decelerating velocity, low viral probability, and degraded operational "
                "health all point to the same conclusion: the system needs stabilization, "
                "not scaling."
            ),
            confidence=min(base_conf + 0.05, 0.85),
            leverage=0.75,
            action="Enter conservative mode. Pause new campaign launches. Focus exclusively "
                   "on retention recovery and operational health restoration.",
            derivation=(
                f"velocity={velocity} AND viral_probability={viral_p:.0%} < 0.30 "
                f"AND health={health:.0%} < 0.65."
            ),
        ))

    # ── Opportunity: low urgency + good health + stable trend → invest in diversification
    if (urgency == "low" and health > 0.80 and velocity in ("steady", "accelerating")
            and risk == "low"):
        patterns.append(EmergentPattern(
            pattern_id=_pid(),
            pattern_type=PatternType.OPPORTUNITY,
            involved_layers=["strategy_planning", "predictive_forecast", "adaptive_learning"],
            title="Stability Window: Strategic Diversification Opportunity",
            description=(
                "Low urgency, healthy operations, and steady growth signal a rare stability "
                "window. This is the optimal time to invest in audience diversification "
                "and long-horizon experiments."
            ),
            confidence=min(base_conf + 0.05, 0.82),
            leverage=0.60,
            action="Allocate 20% of content to audience expansion experiments. "
                   "Test adjacent demographics and novel hook formats.",
            derivation=(
                f"urgency=low AND health={health:.0%} > 0.80 AND "
                f"velocity={velocity} AND risk=low."
            ),
        ))

    # ── Warning: high recursion depth + operational overload (runaway guard)
    recursion = ctx.get("recursion_depth", 0)
    if recursion >= 2 and op_urgency in ("high", "critical"):
        patterns.append(EmergentPattern(
            pattern_id=_pid(),
            pattern_type=PatternType.WARNING,
            involved_layers=["cognitive_orchestrator", "operations_queue"],
            title="Runaway Coordination Risk",
            description=(
                "Deep orchestration recursion combined with operational overload risks "
                "a feedback loop. The coordination system is consuming more resources "
                "than it is freeing."
            ),
            confidence=0.90,
            leverage=0.95,
            action="Abort current coordination cycle. Apply mandatory cooling period. "
                   "Escalate to minimal-mode orchestration.",
            derivation=(
                f"recursion_depth={recursion} ≥ 2 AND operational_urgency={op_urgency}."
            ),
        ))

    return patterns[:_MAX_EMERGENT_PATTERNS]


# ── Public API ─────────────────────────────────────────────────────────────────

def detect(
    channel_id: str,
    platform: str,
    context: Optional[Dict[str, Any]] = None,
) -> EmergentCoordination:
    """
    Detect emergent cross-system patterns.
    Returns EmergentCoordination (pure, no DB writes).
    """
    ctx = context or {}
    base_conf = ctx.get("base_confidence", 0.60)

    patterns = _detect_patterns(ctx, base_conf)

    # Filter by min confidence
    patterns = [p for p in patterns if p.confidence >= _MIN_PATTERN_CONFIDENCE]
    patterns.sort(key=lambda p: p.leverage * p.confidence, reverse=True)

    synergies = [p for p in patterns if p.pattern_type == PatternType.SYNERGY]
    conflicts  = [p for p in patterns if p.pattern_type == PatternType.CONFLICT]

    # Coherence: 1 if all synergies, 0 if all conflicts
    total = len(synergies) + len(conflicts)
    coherence = (len(synergies) / total) if total > 0 else 0.75

    # Opportunity score: weighted average leverage of non-conflict patterns
    non_conflict = [p for p in patterns if p.pattern_type != PatternType.CONFLICT]
    opp_score = (
        sum(p.leverage * p.confidence for p in non_conflict) / len(non_conflict)
        if non_conflict else 0.0
    )

    top = patterns[0] if patterns else None

    ec = EmergentCoordination(
        channel_id=channel_id,
        platform=platform,
        patterns=patterns,
        synergies=synergies,
        conflicts=conflicts,
        top_pattern_id=top.pattern_id if top else None,
        overall_coherence=round(coherence, 3),
        opportunity_score=round(opp_score, 3),
        explanation=(
            f"Emergent coordination: {len(patterns)} patterns detected "
            f"({len(synergies)} synergies, {len(conflicts)} conflicts). "
            f"Coherence: {coherence:.0%}. "
            f"Opportunity score: {opp_score:.0%}. "
            + (f"Top: '{top.title}'." if top else "No significant patterns.")
        ),
    )

    logger.debug(
        "[EmergentCoordination] channel=%s patterns=%d synergies=%d conflicts=%d",
        channel_id, len(patterns), len(synergies), len(conflicts),
    )
    return ec
