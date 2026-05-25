"""
Experimentation Engine.

Proposes controlled A/B test experiments based on performance gaps,
hook rotation needs, and unexplored content parameters.

All functions are pure — no DB access.

Input:
  video_performances: [{viral_score, hook_type, duration_seconds, completion_rate,
                        engagement_rate, title, published_at}]
  current_profile:    {preferred_hook_type, hook_confidence, pacing_style,
                       emotional_intensity, cta_timing_pct, ideal_duration_min,
                       ideal_duration_max}
"""
from __future__ import annotations
import uuid
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_ALL_HOOK_TYPES = ["question", "number", "curiosity", "urgency", "emotional",
                   "challenge", "story", "educational"]

_ALL_PACING_STYLES = ["fast", "medium", "slow"]
_ALL_INTENSITIES   = ["low", "medium", "high"]

_CTA_EXPERIMENTS = [
    {"label": "early_cta",  "timing": 0.65, "description": "Move CTA earlier (65% mark)"},
    {"label": "mid_cta",    "timing": 0.75, "description": "Test mid-video CTA (75% mark)"},
    {"label": "late_cta",   "timing": 0.85, "description": "Use late CTA (85% mark)"},
]


@dataclass
class ExperimentProposal:
    id:               str
    experiment_type:  str   # hook_style | pacing | cta_timing | duration | emotional_intensity
    hypothesis:       str
    suggested_action: str
    expected_outcome: str
    priority:         str   # high | medium | low
    confidence:       float
    basis:            str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "experiment_type": self.experiment_type,
            "hypothesis": self.hypothesis,
            "suggested_action": self.suggested_action,
            "expected_outcome": self.expected_outcome,
            "priority": self.priority,
            "confidence": self.confidence,
            "basis": self.basis,
        }


@dataclass
class ExperimentsResult:
    proposals:   List[ExperimentProposal]
    next_focus:  str
    insights:    List[str]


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


def _untested_hooks(videos: List[Dict[str, Any]]) -> List[str]:
    tested = {v.get("hook_type", "unknown") for v in videos}
    return [h for h in _ALL_HOOK_TYPES if h not in tested]


def _hook_style_experiments(
    videos: List[Dict[str, Any]],
    current_profile: Dict[str, Any],
    avgs: Dict[str, float],
) -> List[ExperimentProposal]:
    proposals: List[ExperimentProposal] = []
    preferred = current_profile.get("preferred_hook_type", "unknown")
    hook_conf  = float(current_profile.get("hook_confidence", 0.5))

    untested = _untested_hooks(videos)
    if untested:
        target = untested[0]
        proposals.append(ExperimentProposal(
            id=str(uuid.uuid4()),
            experiment_type="hook_style",
            hypothesis=f"'{target}' hook style may outperform current preferred hook.",
            suggested_action=f"Create 2 videos using '{target}' hooks this week.",
            expected_outcome="Identify whether an untested hook style resonates with your audience.",
            priority="high" if len(untested) >= 3 else "medium",
            confidence=0.65,
            basis=f"{len(untested)} hook style(s) never tested on this channel.",
        ))

    # Suggest rotation if dominant hook is showing diminishing returns
    if preferred and preferred in avgs:
        dominant_avg = avgs[preferred]
        others = {h: a for h, a in avgs.items() if h != preferred and a > dominant_avg}
        if others:
            challenger = max(others, key=others.__getitem__)
            proposals.append(ExperimentProposal(
                id=str(uuid.uuid4()),
                experiment_type="hook_style",
                hypothesis=(
                    f"'{challenger}' hooks ({avgs[challenger]:.0f}/100 avg) "
                    f"may outperform '{preferred}' ({dominant_avg:.0f}/100)."
                ),
                suggested_action=f"Replace '{preferred}' with '{challenger}' for 3 consecutive videos.",
                expected_outcome="Higher viral scores if audience responds better to challenger hook.",
                priority="medium",
                confidence=min(0.85, 0.50 + len(videos) * 0.02),
                basis=f"'{challenger}' already outperforms preferred style in existing data.",
            ))

    return proposals


def _pacing_experiments(
    videos: List[Dict[str, Any]],
    current_profile: Dict[str, Any],
) -> List[ExperimentProposal]:
    proposals: List[ExperimentProposal] = []
    current_pacing = current_profile.get("pacing_style", "medium")

    completions = [float(v.get("completion_rate", 0)) for v in videos if v.get("completion_rate")]
    avg_comp = _safe_mean(completions)

    if avg_comp < 40 and current_pacing != "fast":
        proposals.append(ExperimentProposal(
            id=str(uuid.uuid4()),
            experiment_type="pacing",
            hypothesis="Faster pacing may improve viewer retention on underperforming content.",
            suggested_action="Create 2 videos with faster pacing — tighter cuts, fewer pauses.",
            expected_outcome=f"Completion rate above current {avg_comp:.0f}% average.",
            priority="high",
            confidence=0.70,
            basis=f"Low average completion ({avg_comp:.0f}%) suggests pacing friction.",
        ))
    elif avg_comp > 65 and current_pacing == "fast":
        proposals.append(ExperimentProposal(
            id=str(uuid.uuid4()),
            experiment_type="pacing",
            hypothesis="Slower, story-driven pacing could deepen engagement when completion is already high.",
            suggested_action="Test 1–2 videos with medium pacing and longer scene durations.",
            expected_outcome="Maintain completion while increasing engagement rate.",
            priority="low",
            confidence=0.55,
            basis=f"High completion ({avg_comp:.0f}%) gives room to test slower formats.",
        ))

    return proposals


def _cta_experiments(
    current_profile: Dict[str, Any],
    avg_engagement: float,
    platform: str,
) -> List[ExperimentProposal]:
    proposals: List[ExperimentProposal] = []
    current_cta = float(current_profile.get("cta_timing_pct", 0.82))

    if avg_engagement < 2.0:
        # Low engagement — try shifting CTA placement
        alternatives = [e for e in _CTA_EXPERIMENTS if abs(e["timing"] - current_cta) > 0.05]
        if alternatives:
            target = alternatives[0]
            proposals.append(ExperimentProposal(
                id=str(uuid.uuid4()),
                experiment_type="cta_timing",
                hypothesis=f"Moving CTA to {target['timing']*100:.0f}% may increase engagement clicks.",
                suggested_action=target["description"] + " in your next 3 uploads.",
                expected_outcome="Higher engagement rate through better-timed audience prompt.",
                priority="high",
                confidence=0.68,
                basis=f"Current engagement ({avg_engagement:.2f}%) is below platform minimum. "
                      f"CTA currently at {current_cta*100:.0f}%.",
            ))

    return proposals


def _duration_experiments(
    videos: List[Dict[str, Any]],
    current_profile: Dict[str, Any],
    platform: str,
) -> List[ExperimentProposal]:
    proposals: List[ExperimentProposal] = []

    durations = [float(v.get("duration_seconds", 0)) for v in videos if v.get("duration_seconds")]
    if not durations:
        return proposals

    avg_dur = _safe_mean(durations)
    min_pref = float(current_profile.get("ideal_duration_min", 30))
    max_pref = float(current_profile.get("ideal_duration_max", 60))

    if platform == "tiktok" and avg_dur > 45:
        proposals.append(ExperimentProposal(
            id=str(uuid.uuid4()),
            experiment_type="duration",
            hypothesis="Shorter content (15–30s) may perform better on TikTok's algorithm.",
            suggested_action="Create 2 videos under 30 seconds and compare performance.",
            expected_outcome="Higher completion and viral score for shorter content.",
            priority="medium",
            confidence=0.72,
            basis=f"Current average duration {avg_dur:.0f}s exceeds TikTok sweet spot.",
        ))
    elif platform == "youtube" and avg_dur < 90:
        proposals.append(ExperimentProposal(
            id=str(uuid.uuid4()),
            experiment_type="duration",
            hypothesis="Longer videos (2–4 min) may get more watch time on YouTube.",
            suggested_action="Test 1–2 videos in the 2–4 minute range with structured sections.",
            expected_outcome="Higher watch time and engagement with deeper content.",
            priority="low",
            confidence=0.60,
            basis=f"Current average duration {avg_dur:.0f}s is short for YouTube audience expectations.",
        ))

    return proposals


def _emotional_intensity_experiments(
    videos: List[Dict[str, Any]],
    current_profile: Dict[str, Any],
) -> List[ExperimentProposal]:
    proposals: List[ExperimentProposal] = []
    current_intensity = current_profile.get("emotional_intensity", "medium")
    engagements = [float(v.get("engagement_rate", 0)) for v in videos if v.get("engagement_rate")]
    avg_eng = _safe_mean(engagements)

    if avg_eng < 1.5 and current_intensity != "high":
        proposals.append(ExperimentProposal(
            id=str(uuid.uuid4()),
            experiment_type="emotional_intensity",
            hypothesis="Higher emotional intensity in scripts may trigger more engagement reactions.",
            suggested_action="Write 2 scripts with stronger emotional arcs — surprise, tension, or inspiration.",
            expected_outcome="Increase in comments, shares, and overall engagement.",
            priority="medium",
            confidence=0.62,
            basis=f"Low engagement ({avg_eng:.2f}%) suggests weak emotional resonance.",
        ))

    return proposals


def propose(
    video_performances: List[Dict[str, Any]],
    current_profile: Dict[str, Any],
    platform: str,
    channel_id: str,
) -> ExperimentsResult:
    p = platform.lower()
    insights: List[str] = []

    if not video_performances:
        return ExperimentsResult(
            proposals=[],
            next_focus="Collect performance data before running experiments.",
            insights=["No performance data available — publish more content first."],
        )

    avgs = _hook_avgs(video_performances)
    engagements = [float(v.get("engagement_rate", 0)) for v in video_performances if v.get("engagement_rate")]
    avg_eng = _safe_mean(engagements)

    all_proposals: List[ExperimentProposal] = []
    all_proposals += _hook_style_experiments(video_performances, current_profile, avgs)
    all_proposals += _pacing_experiments(video_performances, current_profile)
    all_proposals += _cta_experiments(current_profile, avg_eng, p)
    all_proposals += _duration_experiments(video_performances, current_profile, p)
    all_proposals += _emotional_intensity_experiments(video_performances, current_profile)

    # Sort: high → medium → low
    _prio_order = {"high": 0, "medium": 1, "low": 2}
    all_proposals.sort(key=lambda x: _prio_order.get(x.priority, 9))

    # Limit to top 5 actionable experiments
    proposals = all_proposals[:5]

    # Next focus
    if proposals:
        next_focus = proposals[0].suggested_action
    else:
        next_focus = "No experiments needed right now — maintain current strategy."

    # Insights
    insights.append(f"{len(proposals)} experiment(s) proposed for {channel_id} on {p}.")
    untested = _untested_hooks(video_performances)
    if untested:
        insights.append(f"Untested hook styles: {', '.join(untested[:3])}.")
    if avgs:
        best_hook = max(avgs, key=avgs.__getitem__)
        insights.append(f"Best hook so far: '{best_hook}' ({avgs[best_hook]:.0f}/100 avg viral score).")

    logger.info(
        "[ExperimentationEngine] channel=%s platform=%s proposals=%d",
        channel_id, p, len(proposals),
    )

    return ExperimentsResult(proposals=proposals, next_focus=next_focus, insights=insights)
