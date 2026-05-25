"""
Opportunity Prioritizer — pure strategic opportunity ranking engine.

Ranks future growth opportunities by estimated leverage, confidence,
and strategic fit. Integrates predictive signals for forward-looking ranking.

Design:
  - Pure function: no DB access
  - Confidence-aware ranking (low-confidence opportunities are flagged)
  - Leverage-first: prioritizes highest-impact opportunities
  - Explainable scoring
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class Opportunity:
    opportunity_id: str
    title: str
    category: str       # retention | engagement | viral | trend | diversification | platform
    description: str
    leverage_score: float     # 0–100: estimated impact if executed
    confidence: float         # 0.0–1.0
    effort_level: str         # low | medium | high
    time_to_impact_days: int
    risk_level: str           # low | medium | high
    signal_strength: str      # strong | moderate | weak
    action: str
    why_now: str              # reason this is timely

    def to_dict(self) -> Dict[str, Any]:
        return {
            "opportunity_id":       self.opportunity_id,
            "title":                self.title,
            "category":             self.category,
            "description":          self.description,
            "leverage_score":       round(self.leverage_score, 1),
            "confidence":           round(self.confidence, 3),
            "effort_level":         self.effort_level,
            "time_to_impact_days":  self.time_to_impact_days,
            "risk_level":           self.risk_level,
            "signal_strength":      self.signal_strength,
            "action":               self.action,
            "why_now":              self.why_now,
        }


@dataclass
class OpportunityRanking:
    channel_id: str
    platform: str
    opportunities: List[Opportunity] = field(default_factory=list)
    top_opportunity: Optional[str] = None
    highest_leverage_category: Optional[str] = None
    overall_confidence: float = 0.0
    data_quality: str = "insufficient"
    explanation: str = ""

    def high_confidence_opportunities(self) -> List[Opportunity]:
        return [o for o in self.opportunities if o.confidence >= 0.55]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":               self.channel_id,
            "platform":                 self.platform,
            "opportunities":            [o.to_dict() for o in self.opportunities],
            "high_confidence":          [o.to_dict() for o in self.high_confidence_opportunities()],
            "top_opportunity":          self.top_opportunity,
            "highest_leverage_category": self.highest_leverage_category,
            "overall_confidence":       round(self.overall_confidence, 3),
            "data_quality":             self.data_quality,
            "explanation":              self.explanation,
        }


# ── Opportunity library ───────────────────────────────────────────────────────

def _build_opportunities(
    ctx: Dict[str, Any],
    platform: str,
    base_conf: float,
) -> List[Opportunity]:
    risk       = ctx.get("risk_level", "low")
    saturation = ctx.get("saturation_level", "none")
    velocity   = ctx.get("growth_velocity", "steady")
    viral_p    = ctx.get("viral_probability", 0.0)
    fatigue    = ctx.get("fatigue_level", "low")
    trend      = ctx.get("dominant_trend", "stable")

    ops: List[Opportunity] = []

    # Retention improvement (always available, leverage scales with current state)
    retention_leverage = 70.0 if risk in ("high", "critical") else 50.0
    ops.append(Opportunity(
        "retention_improvement",
        "Retention Optimization",
        "retention",
        "Improve video completion rate through pacing and structural changes.",
        leverage_score=retention_leverage,
        confidence=base_conf,
        effort_level="medium",
        time_to_impact_days=7,
        risk_level="low",
        signal_strength="strong" if risk in ("high", "critical") else "moderate",
        action="Shorten videos and move high-value content to first 15 seconds.",
        why_now=(
            f"Retention risk is {risk}. Completion rate is the #1 algorithmic signal."
            if risk in ("high", "critical") else
            "Retention improvements compound: each % gain in completion boosts reach."
        ),
    ))

    # Hook rotation (high leverage if saturation detected)
    if saturation in ("moderate", "high", "critical"):
        ops.append(Opportunity(
            "hook_rotation",
            "Hook Style Rotation",
            "engagement",
            "Introduce new hook formats to break audience desensitization.",
            leverage_score=75.0,
            confidence=min(base_conf + 0.08, 0.90),
            effort_level="low",
            time_to_impact_days=5,
            risk_level="low",
            signal_strength="strong",
            action="Test 2–3 new hook styles in next content batch.",
            why_now=f"Hook saturation level is {saturation} — audience is seeing repetitive openings.",
        ))

    # Viral push window (if momentum is right)
    if viral_p > 0.50 and velocity in ("accelerating", "steady"):
        ops.append(Opportunity(
            "viral_push",
            "Viral Amplification Window",
            "viral",
            "Capitalize on current momentum with higher-frequency testing.",
            leverage_score=85.0,
            confidence=min(base_conf + viral_p * 0.10, 0.88),
            effort_level="medium",
            time_to_impact_days=10,
            risk_level="medium",
            signal_strength="strong" if viral_p > 0.70 else "moderate",
            action="Increase publish frequency and replicate top viral structures.",
            why_now=f"Viral probability is {viral_p:.0%} — momentum window is open.",
        ))

    # Trend capture
    if trend in ("growing", "stable"):
        ops.append(Opportunity(
            "trend_capture",
            "Emerging Trend Alignment",
            "trend",
            "Align upcoming content with detected momentum signals.",
            leverage_score=60.0,
            confidence=max(base_conf - 0.05, 0.30),
            effort_level="low",
            time_to_impact_days=7,
            risk_level="low",
            signal_strength="moderate",
            action="Plan 2–3 trend-aligned videos in next cycle.",
            why_now="Trend signals are active — early movers get disproportionate algorithmic benefit.",
        ))

    # CTA optimization (always moderate leverage)
    ops.append(Opportunity(
        "cta_optimization",
        "CTA Placement Experiment",
        "engagement",
        "Test early vs late CTA placement to maximize saves and comments.",
        leverage_score=45.0,
        confidence=base_conf,
        effort_level="low",
        time_to_impact_days=5,
        risk_level="low",
        signal_strength="moderate",
        action="Split next 6 uploads: 3 with early CTA, 3 with late CTA. Measure engagement delta.",
        why_now="CTA experiments are low-risk and frequently yield 5–15% engagement gains.",
    ))

    # Platform-specific opportunity
    platform_lower = platform.lower()
    if platform_lower == "tiktok":
        ops.append(Opportunity(
            "tiktok_duet_series",
            "TikTok Duet / Stitch Series",
            "platform",
            "Use duet or stitch format to engage with trending creators.",
            leverage_score=55.0,
            confidence=max(base_conf - 0.08, 0.30),
            effort_level="low",
            time_to_impact_days=3,
            risk_level="low",
            signal_strength="moderate",
            action="Identify 2–3 trending videos in niche. Create duet or stitch response.",
            why_now="TikTok algorithm boosts duet/stitch content for discovery reach.",
        ))
    elif platform_lower == "youtube":
        ops.append(Opportunity(
            "youtube_shorts_series",
            "YouTube Shorts Series",
            "platform",
            "Produce a 5-part Shorts series on a single theme for algorithmic bundling.",
            leverage_score=60.0,
            confidence=max(base_conf - 0.05, 0.30),
            effort_level="medium",
            time_to_impact_days=14,
            risk_level="low",
            signal_strength="moderate",
            action="Plan 5-part Shorts series. Upload every 2 days.",
            why_now="YouTube bundles related Shorts for improved discovery reach.",
        ))

    # Audience diversification (lower urgency but high long-term leverage)
    if fatigue not in ("high", "critical"):
        ops.append(Opportunity(
            "audience_diversification",
            "Adjacent Audience Expansion",
            "diversification",
            "Reach an adjacent demographic with a targeted content series.",
            leverage_score=40.0,
            confidence=max(base_conf - 0.10, 0.30),
            effort_level="high",
            time_to_impact_days=21,
            risk_level="medium",
            signal_strength="weak",
            action="Identify adjacent demographic. Produce 3-video test series.",
            why_now="Long-term channel resilience requires audience diversification.",
        ))

    return ops


# ── Public API ────────────────────────────────────────────────────────────────

def prioritize(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    context: Optional[Dict[str, Any]] = None,
) -> OpportunityRanking:
    """
    Rank strategic opportunities by leverage × confidence.
    Returns OpportunityRanking (pure, no DB writes).
    """
    n = len(video_performances)
    quality = "insufficient" if n < 5 else ("low" if n < 10 else ("medium" if n < 20 else "high"))
    base_conf = {"insufficient": 0.30, "low": 0.45, "medium": 0.62, "high": 0.75}.get(quality, 0.40)
    ctx = context or {}

    ops = _build_opportunities(ctx, platform, base_conf)

    # Sort by leverage × confidence (descending)
    ops.sort(key=lambda o: o.leverage_score * o.confidence, reverse=True)

    top = ops[0].opportunity_id if ops else None
    top_cat = ops[0].category if ops else None
    avg_conf = sum(o.confidence for o in ops) / len(ops) if ops else 0.0

    rank = OpportunityRanking(
        channel_id=channel_id,
        platform=platform,
        opportunities=ops,
        top_opportunity=top,
        highest_leverage_category=top_cat,
        overall_confidence=round(min(avg_conf, base_conf), 3),
        data_quality=quality,
        explanation=(
            f"{len(ops)} opportunities ranked for {platform} ({quality} quality). "
            f"Top: {ops[0].title if ops else 'N/A'} "
            f"(leverage {ops[0].leverage_score:.0f}, conf {ops[0].confidence:.0%})."
            if ops else "No opportunities generated."
        ),
    )

    logger.debug(
        "[OpportunityPrioritizer] channel=%s ops=%d top=%s",
        channel_id, len(ops), top,
    )
    return rank
