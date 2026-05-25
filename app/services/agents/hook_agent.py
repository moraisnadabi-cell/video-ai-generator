"""
Hook Agent.

Specialization: hook type performance analysis, fatigue detection, and rotation strategy.
Pure function — no DB access.
"""
from __future__ import annotations
import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional

from app.services.agents.base_agent import AgentOutput, AgentRecommendation, OrchestrationContext

logger = logging.getLogger(__name__)

_SATURATION_THRESHOLD = 4   # same hook N consecutive = fatigue risk
_AGENT_NAME = "HookAgent"
_AGENT_TYPE = "hook"
_ALL_HOOKS  = ["question", "number", "curiosity", "urgency", "emotional",
                "challenge", "story", "educational"]


def _safe_mean(vals: List[float]) -> float:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else 0.0


def _hook_avgs(videos: List[Dict[str, Any]]) -> Dict[str, float]:
    scores: Dict[str, List[float]] = defaultdict(list)
    for v in videos:
        ht = v.get("hook_type", "unknown")
        vs = v.get("viral_score")
        if vs is not None:
            scores[ht].append(float(vs))
    return {ht: _safe_mean(vals) for ht, vals in scores.items() if vals}


def _detect_fatigue(videos: List[Dict[str, Any]]) -> Optional[str]:
    hooks = [v.get("hook_type", "unknown") for v in videos]
    if len(hooks) < _SATURATION_THRESHOLD:
        return None
    recent = hooks[-_SATURATION_THRESHOLD:]
    if len(set(recent)) == 1:
        return recent[0]
    return None


def _untested(videos: List[Dict[str, Any]]) -> List[str]:
    tested = {v.get("hook_type", "unknown") for v in videos}
    return [h for h in _ALL_HOOKS if h not in tested]


def run(ctx: OrchestrationContext) -> AgentOutput:
    videos   = ctx.video_performances
    platform = ctx.platform

    if not videos:
        return AgentOutput(
            agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
            observations=["No video data available for hook analysis."],
            recommendations=[], confidence=0.0, priority="none",
        )

    avgs      = _hook_avgs(videos)
    fatigue   = _detect_fatigue(videos)
    untested  = _untested(videos)
    preferred = ctx.channel_profile.get("preferred_hook_type", "unknown")

    observations: List[str] = []
    recs: List[AgentRecommendation] = []

    if avgs:
        best  = max(avgs, key=avgs.__getitem__)
        worst = min(avgs, key=avgs.__getitem__)
        observations.append(
            f"Best hook: '{best}' ({avgs[best]:.0f}/100 avg viral score across {len(avgs)} style(s))."
        )
        if worst != best and avgs[worst] < 35:
            observations.append(f"Underperforming hook: '{worst}' ({avgs[worst]:.0f}/100).")

        # Vote: recommend the best hook
        recs.append(AgentRecommendation(
            category="hook_style",
            action=f"Prioritize '{best}' hooks in upcoming content.",
            rationale=f"'{best}' hooks average {avgs[best]:.0f}/100 — highest in channel data.",
            confidence=min(0.90, 0.55 + len(videos) * 0.02),
            priority="high" if avgs[best] >= 65 else "medium",
            vote_dimension="hook_style",
            vote_value=best,
            evidence={"hook_avgs": avgs, "n_videos": len(videos)},
        ))

    if fatigue:
        observations.append(
            f"Hook saturation detected: '{fatigue}' used {_SATURATION_THRESHOLD}+ consecutive times."
        )
        alt = _untested(videos)[0] if _untested(videos) else (
            max((h for h in avgs if h != fatigue), key=avgs.get) if len(avgs) > 1 else "curiosity"
        )
        recs.append(AgentRecommendation(
            category="hook_style",
            action=f"Rotate away from '{fatigue}' — test '{alt}' immediately.",
            rationale="Consecutive same-hook usage risks audience desensitization.",
            confidence=0.82,
            priority="high",
            vote_dimension="hook_style",
            vote_value=alt,
            evidence={"fatigued_hook": fatigue, "suggested_rotation": alt},
        ))

    if untested:
        observations.append(f"{len(untested)} hook style(s) never tested: {', '.join(untested[:3])}.")
        recs.append(AgentRecommendation(
            category="hook_style",
            action=f"Experiment with '{untested[0]}' hooks — untested potential.",
            rationale="Untested hook styles may outperform current options for this audience.",
            confidence=0.60,
            priority="medium",
            vote_dimension="experiment_priority",
            vote_value="hook_style",
            evidence={"untested_hooks": untested},
        ))

    confidence = min(0.90, 0.40 + len(videos) * 0.03)
    priority   = "high" if (fatigue or (avgs and max(avgs.values()) < 40)) else "medium"

    logger.info("[HookAgent] channel=%s best_hook=%s fatigue=%s",
                ctx.channel_id, max(avgs, key=avgs.get) if avgs else "n/a", fatigue)

    return AgentOutput(
        agent_name=_AGENT_NAME, agent_type=_AGENT_TYPE,
        observations=observations, recommendations=recs,
        confidence=confidence, priority=priority,
        metadata={"hook_avgs": avgs, "fatigue": fatigue, "untested": untested},
    )
