"""
Growth Sequencer — pure strategic ordering engine.

Determines the optimal sequence for executing strategic initiatives,
experiments, and optimization phases to minimize conflicts and risks.

Design:
  - Pure function: no DB access
  - Risk-aware ordering: stabilize before scaling
  - Adaptive: high-risk channels get conservative sequencing
  - Explainable priority rationale
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Phase labels for sequencing
PHASES = ["stabilize", "optimize", "scale", "diversify"]


@dataclass
class SequenceStep:
    step_number: int
    phase: str
    action: str
    rationale: str
    dependencies: List[str]      # step IDs this depends on
    estimated_duration_days: int
    risk_level: str
    confidence: float
    blocking: bool               # if True, next step should not start until this completes

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_number":              self.step_number,
            "phase":                    self.phase,
            "action":                   self.action,
            "rationale":                self.rationale,
            "dependencies":             self.dependencies,
            "estimated_duration_days":  self.estimated_duration_days,
            "risk_level":               self.risk_level,
            "confidence":               round(self.confidence, 3),
            "blocking":                 self.blocking,
        }


@dataclass
class GrowthSequence:
    channel_id: str
    platform: str
    horizon_days: int
    steps: List[SequenceStep] = field(default_factory=list)
    active_phase: str = "stabilize"
    total_duration_days: int = 0
    parallel_steps: List[List[int]] = field(default_factory=list)  # groups that can run together
    confidence: float = 0.0
    data_quality: str = "insufficient"
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":        self.channel_id,
            "platform":          self.platform,
            "horizon_days":      self.horizon_days,
            "steps":             [s.to_dict() for s in self.steps],
            "active_phase":      self.active_phase,
            "total_duration_days": self.total_duration_days,
            "parallel_steps":    self.parallel_steps,
            "confidence":        round(self.confidence, 3),
            "data_quality":      self.data_quality,
            "explanation":       self.explanation,
        }


# ── Sequence builder ──────────────────────────────────────────────────────────

def _step(
    num: int, phase: str, action: str, rationale: str,
    deps: List[str], duration: int, risk: str, conf: float, blocking: bool = False,
) -> SequenceStep:
    return SequenceStep(
        step_number=num,
        phase=phase,
        action=action,
        rationale=rationale,
        dependencies=deps,
        estimated_duration_days=duration,
        risk_level=risk,
        confidence=conf,
        blocking=blocking,
    )


def _active_phase(risk_level: str, velocity: str) -> str:
    if risk_level in ("high", "critical"):
        return "stabilize"
    if velocity == "accelerating":
        return "scale"
    if velocity in ("decelerating", "stalled"):
        return "optimize"
    return "optimize"


# ── Public API ────────────────────────────────────────────────────────────────

def sequence(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    horizon_days: int = 30,
    context: Optional[Dict[str, Any]] = None,
) -> GrowthSequence:
    """
    Build an ordered growth sequence for the channel.
    Returns GrowthSequence (pure, no DB writes).
    """
    n = len(video_performances)
    quality = "insufficient" if n < 5 else ("low" if n < 10 else ("medium" if n < 20 else "high"))
    base_conf = {"insufficient": 0.30, "low": 0.45, "medium": 0.62, "high": 0.75}.get(quality, 0.40)
    ctx = context or {}

    risk_level = ctx.get("risk_level", "low")
    velocity   = ctx.get("growth_velocity", "steady")
    saturation = ctx.get("saturation_level", "none")
    fatigue    = ctx.get("fatigue_level", "low")

    active_phase = _active_phase(risk_level, velocity)
    steps: List[SequenceStep] = []
    num = 1

    # ── Phase 1: Stabilize (always first if risk is elevated)
    if risk_level in ("high", "critical") or fatigue in ("high", "critical"):
        steps.append(_step(
            num, "stabilize",
            "Run Retention Recovery Sprint",
            f"Risk level is {risk_level}. Stabilize completion rate before scaling.",
            [], 7, "medium", base_conf, blocking=True,
        ))
        num += 1
        steps.append(_step(
            num, "stabilize",
            "Audit and Prune Underperforming Content Patterns",
            "Identify structures driving low completion and remove from rotation.",
            [f"step_{num-1}"], 5, "low", base_conf,
        ))
        num += 1

    # ── Phase 2: Optimize
    if saturation in ("moderate", "high", "critical"):
        steps.append(_step(
            num, "optimize",
            "Launch Hook Rotation Campaign",
            f"Hook saturation detected ({saturation}). Introduce fresh styles.",
            [f"step_{n}" for n in range(1, num)], 10, "low", base_conf,
        ))
        num += 1

    steps.append(_step(
        num, "optimize",
        "Run Pacing A/B Experiment",
        "Test tight vs loose pacing on equal video samples.",
        [f"step_{n}" for n in range(1, num)], 7, "low", base_conf,
    ))
    num += 1

    steps.append(_step(
        num, "optimize",
        "Evaluate CTA Placement Variants",
        "Test early vs late CTA to maximize engagement without hurting completion.",
        [f"step_{num-1}"], 7, "low", base_conf,
    ))
    num += 1

    # ── Phase 3: Scale (if horizon allows)
    if horizon_days >= 21:
        steps.append(_step(
            num, "scale",
            "Increase Upload Frequency by 20%",
            f"Scale publishing cadence after optimization baseline is confirmed.",
            [f"step_{num-1}"], 14, "medium", max(base_conf - 0.05, 0.30),
        ))
        num += 1

        if velocity == "accelerating":
            steps.append(_step(
                num, "scale",
                "Replicate Top-3 Structural Patterns at Higher Volume",
                "Double down on proven structures while momentum is active.",
                [f"step_{num-1}"], 10, "medium", max(base_conf - 0.05, 0.30),
            ))
            num += 1

    # ── Phase 4: Diversify (if horizon >= 60 days)
    if horizon_days >= 60:
        steps.append(_step(
            num, "diversify",
            "Launch Audience Diversification Campaign",
            "Expand to adjacent demographics after core audience is stable.",
            [f"step_{n}" for n in range(max(1, num-2), num)], 21, "medium",
            max(base_conf - 0.10, 0.30),
        ))
        num += 1

    # Identify parallel-safe steps (non-blocking steps in same phase)
    phase_groups: Dict[str, List[int]] = {}
    for s in steps:
        phase_groups.setdefault(s.phase, []).append(s.step_number)
    parallel = [grp for grp in phase_groups.values() if len(grp) > 1]

    total_duration = sum(s.estimated_duration_days for s in steps if s.blocking)
    total_duration += max((s.estimated_duration_days for s in steps if not s.blocking), default=0)

    gs = GrowthSequence(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        steps=steps,
        active_phase=active_phase,
        total_duration_days=min(total_duration, horizon_days),
        parallel_steps=parallel,
        confidence=round(base_conf, 3),
        data_quality=quality,
        explanation=(
            f"{len(steps)}-step growth sequence for {horizon_days}-day horizon. "
            f"Active phase: {active_phase}. "
            f"Est. total duration: {min(total_duration, horizon_days)} days."
        ),
    )

    logger.debug(
        "[GrowthSequencer] channel=%s steps=%d phase=%s duration=%d",
        channel_id, len(steps), active_phase, gs.total_duration_days,
    )
    return gs
