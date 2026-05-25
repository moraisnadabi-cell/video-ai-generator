"""
Campaign Architect — pure content campaign planner.

Builds coordinated content campaigns with thematic sequencing,
hook evolution schedules, and audience novelty management.

Design:
  - Pure function: no DB access
  - Platform-aware pacing
  - Campaign diversity limits (anti-overoptimization)
  - Explainable campaign structure
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Max campaigns per plan to avoid over-optimization
_MAX_CAMPAIGNS = 4

# Platform-specific upload cadences (videos/week)
_PLATFORM_CADENCE: Dict[str, float] = {
    "tiktok":    5.0,
    "youtube":   2.0,
    "instagram": 3.5,
    "default":   3.0,
}


@dataclass
class CampaignVideo:
    sequence_position: int
    theme: str
    hook_style: str
    cta_type: str
    duration_target_seconds: int
    notes: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sequence_position":       self.sequence_position,
            "theme":                   self.theme,
            "hook_style":              self.hook_style,
            "cta_type":                self.cta_type,
            "duration_target_seconds": self.duration_target_seconds,
            "notes":                   self.notes,
        }


@dataclass
class Campaign:
    campaign_id: str
    name: str
    theme: str
    objective: str
    platform: str
    video_count: int
    duration_days: int
    videos: List[CampaignVideo] = field(default_factory=list)
    hook_rotation_schedule: List[str] = field(default_factory=list)
    novelty_score: float = 0.0     # 0–1: how different from current pattern
    expected_completion_boost: float = 0.0
    confidence: float = 0.0
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "campaign_id":                self.campaign_id,
            "name":                       self.name,
            "theme":                      self.theme,
            "objective":                  self.objective,
            "platform":                   self.platform,
            "video_count":                self.video_count,
            "duration_days":              self.duration_days,
            "videos":                     [v.to_dict() for v in self.videos],
            "hook_rotation_schedule":     self.hook_rotation_schedule,
            "novelty_score":              round(self.novelty_score, 3),
            "expected_completion_boost":  round(self.expected_completion_boost, 3),
            "confidence":                 round(self.confidence, 3),
            "notes":                      self.notes,
        }


@dataclass
class CampaignPlan:
    channel_id: str
    platform: str
    horizon_days: int
    campaigns: List[Campaign] = field(default_factory=list)
    total_videos_planned: int = 0
    diversity_index: float = 0.0    # 0–1
    confidence: float = 0.0
    data_quality: str = "insufficient"
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":           self.channel_id,
            "platform":             self.platform,
            "horizon_days":         self.horizon_days,
            "campaigns":            [c.to_dict() for c in self.campaigns],
            "total_videos_planned": self.total_videos_planned,
            "diversity_index":      round(self.diversity_index, 3),
            "confidence":           round(self.confidence, 3),
            "data_quality":         self.data_quality,
            "explanation":          self.explanation,
        }


# ── Campaign templates ────────────────────────────────────────────────────────

_HOOK_STYLES = [
    "bold_statement", "rhetorical_question", "shock_open",
    "storytelling_hook", "data_reveal", "relatable_pain_point",
]

_CTA_TYPES = ["follow_for_more", "comment_challenge", "save_for_later", "share_if_relatable"]

_DURATION_BY_PLATFORM: Dict[str, int] = {
    "tiktok": 30, "youtube": 60, "instagram": 45, "default": 45,
}


def _campaign_videos(
    theme: str, count: int, platform: str, hook_offset: int = 0
) -> List[CampaignVideo]:
    duration = _DURATION_BY_PLATFORM.get(platform.lower(), 45)
    videos = []
    for i in range(count):
        hook_idx = (hook_offset + i) % len(_HOOK_STYLES)
        cta_idx  = i % len(_CTA_TYPES)
        videos.append(CampaignVideo(
            sequence_position=i + 1,
            theme=theme,
            hook_style=_HOOK_STYLES[hook_idx],
            cta_type=_CTA_TYPES[cta_idx],
            duration_target_seconds=duration,
            notes=(
                f"Sequence {i+1}/{count}. "
                + ("Establish theme." if i == 0 else
                   "Build on previous." if i < count - 1 else
                   "Campaign closer with strong CTA.")
            ),
        ))
    return videos


# ── Public API ────────────────────────────────────────────────────────────────

def design(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    horizon_days: int = 30,
    context: Optional[Dict[str, Any]] = None,
) -> CampaignPlan:
    """
    Design a set of coordinated content campaigns for the horizon.
    Returns CampaignPlan (pure, no DB writes).
    """
    n = len(video_performances)
    quality = "insufficient" if n < 5 else ("low" if n < 10 else ("medium" if n < 20 else "high"))
    base_conf = {"insufficient": 0.30, "low": 0.45, "medium": 0.62, "high": 0.75}.get(quality, 0.40)
    ctx = context or {}

    cadence = _PLATFORM_CADENCE.get(platform.lower(), _PLATFORM_CADENCE["default"])
    total_videos = int(cadence * horizon_days / 7)
    weeks = horizon_days // 7 or 1

    # Diversity limit: max _MAX_CAMPAIGNS campaigns
    num_campaigns = min(_MAX_CAMPAIGNS, max(1, weeks // 2))
    videos_per_campaign = max(2, total_videos // num_campaigns)

    saturation = ctx.get("saturation_level", "none")
    risk       = ctx.get("risk_level", "low")

    campaigns: List[Campaign] = []

    # Campaign 1: Hook Rotation (always first)
    c1_count = videos_per_campaign
    campaigns.append(Campaign(
        campaign_id="hook_rotation_campaign",
        name="Hook Style Rotation",
        theme="Content Format Experimentation",
        objective="Refresh hook repertoire and identify best-performing styles.",
        platform=platform,
        video_count=c1_count,
        duration_days=min(horizon_days, 14),
        videos=_campaign_videos("format_test", c1_count, platform, hook_offset=0),
        hook_rotation_schedule=_HOOK_STYLES[:min(c1_count, len(_HOOK_STYLES))],
        novelty_score=0.80,
        expected_completion_boost=0.06,
        confidence=base_conf,
        notes="Test each hook style in rotation. Document performance per style.",
    ))

    # Campaign 2: Retention Recovery (if at risk)
    if risk in ("high", "critical") or saturation in ("high", "critical"):
        c2_count = max(2, videos_per_campaign - 1)
        campaigns.append(Campaign(
            campaign_id="retention_recovery_campaign",
            name="Retention Recovery Series",
            theme="Short-Form Optimization",
            objective="Improve completion rate via shortened, high-impact content.",
            platform=platform,
            video_count=c2_count,
            duration_days=min(horizon_days, 14),
            videos=_campaign_videos("short_impact", c2_count, platform, hook_offset=2),
            hook_rotation_schedule=["bold_statement", "data_reveal"],
            novelty_score=0.60,
            expected_completion_boost=0.10,
            confidence=min(base_conf + 0.08, 0.85),
            notes="All videos ≤45s. Focus on first-15-second impact.",
        ))

    # Campaign 3: Trend Alignment (if horizon >= 21 days)
    if horizon_days >= 21 and len(campaigns) < num_campaigns:
        c3_count = videos_per_campaign
        campaigns.append(Campaign(
            campaign_id="trend_alignment_campaign",
            name="Trend Alignment Series",
            theme="Audience Growth",
            objective="Capitalize on detected momentum signals in viral score.",
            platform=platform,
            video_count=c3_count,
            duration_days=min(horizon_days - 14, 14),
            videos=_campaign_videos("trend_aligned", c3_count, platform, hook_offset=3),
            hook_rotation_schedule=["storytelling_hook", "relatable_pain_point"],
            novelty_score=0.55,
            expected_completion_boost=0.04,
            confidence=max(base_conf - 0.05, 0.30),
            notes="Align themes with top momentum metric from trend forecast.",
        ))

    # Campaign 4: Diversification (90-day+ plans)
    if horizon_days >= 60 and len(campaigns) < _MAX_CAMPAIGNS:
        c4_count = max(3, videos_per_campaign)
        campaigns.append(Campaign(
            campaign_id="diversification_campaign",
            name="Audience Diversification Series",
            theme="New Segment Exploration",
            objective="Expand reach to adjacent audience segments.",
            platform=platform,
            video_count=c4_count,
            duration_days=min(horizon_days - 28, 30),
            videos=_campaign_videos("new_segment", c4_count, platform, hook_offset=1),
            hook_rotation_schedule=["rhetorical_question", "shock_open", "storytelling_hook"],
            novelty_score=0.90,
            expected_completion_boost=0.02,
            confidence=max(base_conf - 0.12, 0.30),
            notes="Target adjacent demographics. Track cross-segment engagement.",
        ))

    # Diversity index = unique themes / total campaigns
    themes = {c.theme for c in campaigns}
    div_idx = len(themes) / len(campaigns) if campaigns else 0.0

    total_planned = sum(c.video_count for c in campaigns)

    cp = CampaignPlan(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        campaigns=campaigns,
        total_videos_planned=total_planned,
        diversity_index=round(div_idx, 3),
        confidence=round(base_conf, 3),
        data_quality=quality,
        explanation=(
            f"{len(campaigns)} campaigns planned for {horizon_days}-day horizon "
            f"on {platform} ({total_planned} total videos). "
            f"Diversity index: {div_idx:.0%}."
        ),
    )

    logger.debug(
        "[CampaignArchitect] channel=%s campaigns=%d total_videos=%d diversity=%.2f",
        channel_id, len(campaigns), total_planned, div_idx,
    )
    return cp
