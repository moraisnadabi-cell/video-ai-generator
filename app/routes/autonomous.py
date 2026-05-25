"""
Autonomous Creator Intelligence Layer — API routes.

GET /autonomous/channels/{channel_id}/strategy
GET /autonomous/channels/{channel_id}/experiments
GET /autonomous/channels/{channel_id}/platform-analysis
GET /autonomous/channels/{channel_id}/content-plan
GET /autonomous/channels/{channel_id}/audience-evolution
GET /autonomous/channels/{channel_id}/trend-opportunities
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.analytics.retention import RetentionSnapshot
from app.models.autonomous.strategic_memory import StrategicMemory
from app.models.intelligence.viral_score import ViralScore
from app.models.social.channel import SocialChannel
from app.models.social.video import SocialVideo
from app.schemas.autonomous.responses import (
    AudienceEvolutionOut,
    ContentPlanOut,
    ContentSlotOut,
    ExperimentProposalOut,
    ExperimentsOut,
    GrowthOpportunityOut,
    NicheIntelligenceOut,
    NicheOut,
    PlatformAnalysisOut,
    PlatformStatsOut,
    StrategyReportOut,
    TrendOpportunitiesOut,
    TrendOpportunityOut,
)
from app.services.autonomous import (
    audience_evolution as aud_evo_svc,
    content_planner as content_svc,
    experimentation_engine as exp_svc,
    niche_intelligence as niche_svc,
    platform_decision as platform_svc,
    strategy_engine as strategy_svc,
    trend_detector as trend_svc,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/autonomous", tags=["Autonomous Intelligence"])


# ── Shared helpers ────────────────────────────────────────────────────────────

async def _channel_or_404(channel_id: str, db: AsyncSession) -> SocialChannel:
    r = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
    ch = r.scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    return ch


def _platform_str(channel: SocialChannel) -> str:
    p = channel.platform
    return p.value if hasattr(p, "value") else str(p)


async def _build_video_performances(
    channel_id: str,
    platform: str,
    db: AsyncSession,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """
    Assembles a list of video performance dicts by joining SocialVideo,
    AnalyticsSnapshot, ViralScore, and hook detection.
    """
    from app.services.intelligence.hook_analyzer import analyze as detect_hook

    vids_r = await db.execute(
        select(SocialVideo)
        .where(SocialVideo.channel_id == channel_id)
        .order_by(desc(SocialVideo.published_at))
        .limit(limit)
    )
    videos = list(vids_r.scalars().all())

    performances: List[Dict[str, Any]] = []
    for video in videos:
        # Latest analytics snapshot
        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == video.id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()

        # Latest viral score
        vs_r = await db.execute(
            select(ViralScore)
            .where(ViralScore.video_id == video.id)
            .order_by(desc(ViralScore.computed_at))
            .limit(1)
        )
        vs = vs_r.scalar_one_or_none()

        # Hook type from title
        hook_type = "unknown"
        if video.title:
            try:
                ha = detect_hook(title=video.title, description=video.description or "")
                hook_type = ha.primary_hook
            except Exception:
                pass

        performances.append({
            "video_id":        video.id,
            "title":           video.title or "",
            "published_at":    video.published_at,
            "duration_seconds": video.duration_seconds,
            "hook_type":       hook_type,
            "viral_score":     vs.viral_score if vs else None,
            "classification":  vs.classification if vs else None,
            "views":           snap.views if snap else None,
            "completion_rate": snap.completion_rate if snap else None,
            "engagement_rate": snap.engagement_rate if snap else None,
        })

    return [p for p in performances if p["viral_score"] is not None or p["views"] is not None]


async def _persist_memory(
    channel_id: str,
    platform: str,
    memory_type: str,
    title: str,
    summary: str,
    payload: Dict[str, Any],
    confidence: float,
    db: AsyncSession,
) -> None:
    """Save a StrategicMemory record (fire-and-forget, errors logged but not raised)."""
    try:
        mem = StrategicMemory(
            channel_id=channel_id,
            platform=platform,
            memory_type=memory_type,
            title=title,
            summary=summary,
            payload=payload,
            confidence=confidence,
        )
        db.add(mem)
        await db.commit()
    except Exception as exc:
        logger.warning("[Autonomous] memory persist failed: %s", exc)
        await db.rollback()


# ── GET /autonomous/channels/{channel_id}/strategy ───────────────────────────

@router.get("/channels/{channel_id}/strategy", response_model=StrategyReportOut)
async def channel_strategy(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Generate a strategic health report for the channel."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)
    now      = datetime.now(timezone.utc)

    perfs = await _build_video_performances(channel_id, platform, db)
    report = strategy_svc.analyse(
        video_performances=perfs,
        channel_snapshots=[],
        platform=platform,
        channel_id=channel_id,
    )

    await _persist_memory(
        channel_id=channel_id,
        platform=platform,
        memory_type="strategy_report",
        title=f"Strategy report — {report.overall_health}",
        summary=f"Health {report.overall_health} ({report.health_score:.0f}/100). "
                f"{len(perfs)} videos analysed.",
        payload={
            "overall_health": report.overall_health,
            "health_score": report.health_score,
            "winning_formats": report.winning_formats,
            "declining_formats": report.declining_formats,
        },
        confidence=report.confidence,
        db=db,
    )

    return StrategyReportOut(
        channel_id=channel_id,
        platform=platform,
        overall_health=report.overall_health,
        health_score=report.health_score,
        winning_formats=report.winning_formats,
        declining_formats=report.declining_formats,
        strategic_priorities=report.strategic_priorities,
        growth_opportunities=[
            GrowthOpportunityOut(**opp.to_dict())
            for opp in report.growth_opportunities
        ],
        content_risks=report.content_risks,
        confidence=report.confidence,
        analysis_period_days=report.analysis_period_days,
        insights=report.insights,
        generated_at=now,
    )


# ── GET /autonomous/channels/{channel_id}/experiments ────────────────────────

@router.get("/channels/{channel_id}/experiments", response_model=ExperimentsOut)
async def channel_experiments(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Propose controlled A/B experiments based on channel performance data."""
    from app.models.adaptive.channel_profile import AdaptiveChannelProfile

    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)
    now      = datetime.now(timezone.utc)

    perfs = await _build_video_performances(channel_id, platform, db)

    # Load adaptive profile for current parameter state
    prof_r = await db.execute(
        select(AdaptiveChannelProfile)
        .where(AdaptiveChannelProfile.channel_id == channel_id)
    )
    profile = prof_r.scalar_one_or_none()
    current_profile: Dict[str, Any] = {}
    if profile:
        current_profile = {
            "preferred_hook_type":  profile.preferred_hook_type,
            "hook_confidence":      profile.hook_confidence,
            "pacing_style":         profile.pacing_style,
            "emotional_intensity":  profile.emotional_intensity,
            "cta_timing_pct":       profile.cta_timing_pct,
            "ideal_duration_min":   profile.ideal_duration_min,
            "ideal_duration_max":   profile.ideal_duration_max,
        }

    result = exp_svc.propose(
        video_performances=perfs,
        current_profile=current_profile,
        platform=platform,
        channel_id=channel_id,
    )

    await _persist_memory(
        channel_id=channel_id,
        platform=platform,
        memory_type="experiment_proposal",
        title=f"{len(result.proposals)} experiment(s) proposed",
        summary=result.next_focus,
        payload={"proposals": [p.to_dict() for p in result.proposals]},
        confidence=result.proposals[0].confidence if result.proposals else 0.5,
        db=db,
    )

    return ExperimentsOut(
        channel_id=channel_id,
        platform=platform,
        proposals=[
            ExperimentProposalOut(
                id=p.id,
                experiment_type=p.experiment_type,
                hypothesis=p.hypothesis,
                suggested_action=p.suggested_action,
                expected_outcome=p.expected_outcome,
                priority=p.priority,
                confidence=p.confidence,
                basis=p.basis,
            )
            for p in result.proposals
        ],
        next_focus=result.next_focus,
        insights=result.insights,
        generated_at=now,
    )


# ── GET /autonomous/channels/{channel_id}/platform-analysis ──────────────────

@router.get("/channels/{channel_id}/platform-analysis", response_model=PlatformAnalysisOut)
async def channel_platform_analysis(channel_id: str, db: AsyncSession = Depends(get_db)):
    """
    Compare this channel's performance against platform benchmarks
    and surface cross-platform opportunities.
    """
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)
    now      = datetime.now(timezone.utc)

    perfs = await _build_video_performances(channel_id, platform, db)
    platform_data = {platform: perfs}

    result = platform_svc.analyse(platform_data=platform_data, channel_id=channel_id)

    await _persist_memory(
        channel_id=channel_id,
        platform=platform,
        memory_type="platform_decision",
        title=f"Platform analysis — strongest: {result.strongest_platform or 'n/a'}",
        summary="; ".join(result.recommendations[:2]) if result.recommendations else "No recommendations.",
        payload={"strongest_platform": result.strongest_platform,
                 "recommendations": result.recommendations},
        confidence=0.75,
        db=db,
    )

    return PlatformAnalysisOut(
        channel_id=channel_id,
        platforms_analyzed=result.platforms_analyzed,
        strongest_platform=result.strongest_platform,
        platform_stats=[
            PlatformStatsOut(**s.to_dict()) for s in result.platform_stats
        ],
        recommendations=result.recommendations,
        cross_platform_opportunities=result.cross_platform_opportunities,
        generated_at=now,
    )


# ── GET /autonomous/channels/{channel_id}/content-plan ───────────────────────

@router.get("/channels/{channel_id}/content-plan", response_model=ContentPlanOut)
async def channel_content_plan(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Generate a 7-day content plan with posting cadence and hook recommendations."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)
    now      = datetime.now(timezone.utc)

    perfs = await _build_video_performances(channel_id, platform, db)

    # Derive health from strategy engine (needed for cadence)
    strategy = strategy_svc.analyse(
        video_performances=perfs,
        channel_snapshots=[],
        platform=platform,
        channel_id=channel_id,
    )

    result = content_svc.plan(
        video_performances=perfs,
        overall_health=strategy.overall_health,
        platform=platform,
        channel_id=channel_id,
    )

    await _persist_memory(
        channel_id=channel_id,
        platform=platform,
        memory_type="content_plan",
        title=f"Content plan — {result.suggested_cadence}",
        summary=f"7-day plan. Cadence: {result.suggested_cadence}. "
                f"{len(result.weekly_schedule)} slot(s) scheduled.",
        payload={"cadence": result.suggested_cadence,
                 "slots": [s.to_dict() for s in result.weekly_schedule]},
        confidence=0.70,
        db=db,
    )

    return ContentPlanOut(
        channel_id=channel_id,
        platform=platform,
        planning_horizon=result.planning_horizon,
        suggested_cadence=result.suggested_cadence,
        content_mix=result.content_mix,
        topic_directions=result.topic_directions,
        avoid_patterns=result.avoid_patterns,
        weekly_schedule=[
            ContentSlotOut(**s.to_dict()) for s in result.weekly_schedule
        ],
        insights=result.insights,
        generated_at=now,
    )


# ── GET /autonomous/channels/{channel_id}/audience-evolution ─────────────────

@router.get("/channels/{channel_id}/audience-evolution", response_model=AudienceEvolutionOut)
async def channel_audience_evolution(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Detect audience behaviour shifts — fatigue, saturation, and adaptation signals."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)
    now      = datetime.now(timezone.utc)

    perfs = await _build_video_performances(channel_id, platform, db)
    result = aud_evo_svc.analyse(
        video_performances=perfs,
        platform=platform,
        channel_id=channel_id,
    )

    await _persist_memory(
        channel_id=channel_id,
        platform=platform,
        memory_type="audience_shift",
        title=f"Audience evolution — fatigue: {result.audience_fatigue_level}",
        summary=f"Completion: {result.completion_trend}. Engagement: {result.engagement_trend}. "
                f"Fatigue: {result.audience_fatigue_level}.",
        payload={
            "audience_fatigue_level": result.audience_fatigue_level,
            "hook_saturation": result.hook_saturation_detected,
            "completion_trend": result.completion_trend,
            "engagement_trend": result.engagement_trend,
        },
        confidence=0.72,
        db=db,
    )

    return AudienceEvolutionOut(
        channel_id=channel_id,
        platform=platform,
        analysis_period_days=result.analysis_period_days,
        hook_saturation_detected=result.hook_saturation_detected,
        completion_trend=result.completion_trend,
        engagement_trend=result.engagement_trend,
        pacing_adaptation_needed=result.pacing_adaptation_needed,
        audience_fatigue_level=result.audience_fatigue_level,
        recommended_adaptations=result.recommended_adaptations,
        insights=result.insights,
        generated_at=now,
    )


# ── GET /autonomous/channels/{channel_id}/trend-opportunities ────────────────

@router.get("/channels/{channel_id}/trend-opportunities", response_model=TrendOpportunitiesOut)
async def channel_trend_opportunities(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Detect rising performance trends and surface actionable opportunities."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)
    now      = datetime.now(timezone.utc)

    perfs = await _build_video_performances(channel_id, platform, db)
    result = trend_svc.detect(
        video_performances=perfs,
        platform=platform,
        channel_id=channel_id,
    )

    await _persist_memory(
        channel_id=channel_id,
        platform=platform,
        memory_type="trend_opportunity",
        title=result.top_signal or "No trend signals detected",
        summary=f"{len(result.opportunities)} opportunity(ies) detected.",
        payload={"opportunities": [o.to_dict() for o in result.opportunities]},
        confidence=result.opportunities[0].confidence if result.opportunities else 0.5,
        db=db,
    )

    return TrendOpportunitiesOut(
        channel_id=channel_id,
        platform=platform,
        opportunities=[
            TrendOpportunityOut(**o.to_dict()) for o in result.opportunities
        ],
        top_signal=result.top_signal,
        insights=result.insights,
        generated_at=now,
    )
