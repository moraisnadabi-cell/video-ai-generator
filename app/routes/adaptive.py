"""
Adaptive AI Script Optimization Engine — API routes.

GET  /adaptive/channels/{channel_id}/profile
GET  /adaptive/channels/{channel_id}/memory
GET  /adaptive/channels/{channel_id}/optimization-history
POST /adaptive/channels/{channel_id}/refresh-learning
GET  /adaptive/videos/{video_id}/adaptation-analysis
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.adaptive.channel_profile import AdaptiveChannelProfile
from app.models.adaptive.learning_signal import LearningSignal
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.analytics.retention import RetentionSnapshot
from app.models.intelligence.viral_score import ViralScore
from app.models.intelligence.pattern import ViralPattern
from app.models.recommendation.recommendation import RecommendationSession
from app.models.social.channel import SocialChannel
from app.models.social.video import SocialVideo
from app.schemas.adaptive.responses import (
    AdaptationAnalysisOut,
    AdaptiveParametersOut,
    ChannelAdaptiveProfileOut,
    ChannelMemoryOut,
    LearningSignalOut,
    OptimizationHistoryEntry,
    OptimizationHistoryOut,
    RefreshLearningOut,
)
from app.services.adaptive import (
    adaptive_script_engine,
    performance_memory,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/adaptive", tags=["Adaptive AI Engine"])


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _channel_or_404(channel_id: str, db: AsyncSession) -> SocialChannel:
    r = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
    ch = r.scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    return ch


def _platform_str(channel: SocialChannel) -> str:
    p = channel.platform
    return p.value if hasattr(p, "value") else str(p)


def _params_to_out(params: adaptive_script_engine.AdaptiveParameters) -> AdaptiveParametersOut:
    return AdaptiveParametersOut(
        hook_style=params.hook_style,
        hook_confidence=params.hook_confidence,
        intro_style=params.intro_style,
        pacing_style=params.pacing_style,
        emotional_intensity=params.emotional_intensity,
        cta_timing_pct=params.cta_timing_pct,
        cta_timing_label=params.cta_timing_label,
        ideal_duration_range=params.ideal_duration_range,
        prompt_modifiers=params.prompt_modifiers,
        source_signals=params.source_signals,
        version_hash=params.version_hash,
    )


# ── Feedback loop signal harvester ───────────────────────────────────────────

async def _harvest_signals(
    channel: SocialChannel,
    platform: str,
    db: AsyncSession,
) -> int:
    """
    Collect performance signals from existing analytics/intelligence data
    and write them as LearningSignals.  Called during refresh-learning.
    Returns the count of new signals recorded.
    """
    from app.services.intelligence.hook_analyzer import analyze as detect_hook
    from app.services.analytics.metrics_processor import retention_drop_rate

    count = 0
    vids_r = await db.execute(
        select(SocialVideo).where(SocialVideo.channel_id == channel.id)
    )
    videos = list(vids_r.scalars().all())

    for video in videos:
        # ── Viral score signal ────────────────────────────────────────────────
        vs_r = await db.execute(
            select(ViralScore)
            .where(ViralScore.video_id == video.id)
            .order_by(desc(ViralScore.computed_at))
            .limit(1)
        )
        vs = vs_r.scalar_one_or_none()
        if vs:
            await performance_memory.record_signal(
                channel_id=channel.id,
                platform=platform,
                signal_type="viral_score",
                signal_value=vs.viral_score / 100,   # normalise to 0–1
                context={"classification": vs.classification, "confidence": vs.confidence},
                video_id=video.id,
                db=db,
            )
            count += 1

        # ── Hook performance signal ───────────────────────────────────────────
        max_r = await db.execute(
            select(func.max(RetentionSnapshot.collected_at))
            .where(RetentionSnapshot.video_id == video.id)
        )
        max_ts = max_r.scalar()
        if max_ts:
            pts_r = await db.execute(
                select(RetentionSnapshot)
                .where(
                    RetentionSnapshot.video_id == video.id,
                    RetentionSnapshot.collected_at == max_ts,
                    RetentionSnapshot.timestamp_second <= 30,
                )
                .order_by(desc(RetentionSnapshot.timestamp_second))
                .limit(1)
            )
            pt = pts_r.scalar_one_or_none()
            if pt and video.title:
                ha = detect_hook(title=video.title, description=video.description or "")
                await performance_memory.record_signal(
                    channel_id=channel.id,
                    platform=platform,
                    signal_type="hook_performance",
                    signal_value=pt.retention_percentage,
                    context={"hook_type": ha.primary_hook, "video_title": (video.title or "")[:60]},
                    video_id=video.id,
                    db=db,
                )
                count += 1

        # ── Engagement signal ─────────────────────────────────────────────────
        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == video.id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()
        if snap and snap.engagement_rate:
            benchmarks = {"youtube": (1.0, 4.0), "tiktok": (3.0, 10.0)}
            lo, hi = benchmarks.get(platform, (1.0, 4.0))
            norm_eng = min(1.0, max(0.0, (snap.engagement_rate - lo) / max(hi - lo, 1)))
            await performance_memory.record_signal(
                channel_id=channel.id,
                platform=platform,
                signal_type="engagement",
                signal_value=norm_eng,
                context={"raw_engagement_rate": snap.engagement_rate},
                video_id=video.id,
                db=db,
            )
            count += 1

        # ── Duration fit signal ───────────────────────────────────────────────
        if snap and video.duration_seconds and snap.completion_rate:
            from app.services.intelligence.performance_analyzer import _DURATION_BUCKETS
            bucket = "unknown"
            for label, lo_s, hi_s in _DURATION_BUCKETS:
                if lo_s <= video.duration_seconds <= hi_s:
                    bucket = label
                    break
            await performance_memory.record_signal(
                channel_id=channel.id,
                platform=platform,
                signal_type="duration_fit",
                signal_value=snap.completion_rate / 100,
                context={"duration_bucket": bucket, "duration_seconds": video.duration_seconds},
                video_id=video.id,
                db=db,
            )
            count += 1

    return count


# ── GET /adaptive/channels/{channel_id}/profile ───────────────────────────────

@router.get("/channels/{channel_id}/profile", response_model=ChannelAdaptiveProfileOut)
async def channel_profile(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Return the current adaptive profile for a channel."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    profile = await performance_memory.get_or_create_profile(channel_id, platform, db)

    # Build live adaptive params from signals
    signals = await performance_memory.get_channel_signals(channel_id, db)
    params = adaptive_script_engine.build(
        signals=signals,
        platform=platform,
        channel_id=channel_id,
        ideal_duration_min=profile.ideal_duration_min,
        ideal_duration_max=profile.ideal_duration_max,
    )

    return ChannelAdaptiveProfileOut(
        channel_id=channel_id,
        platform=platform,
        preferred_hook_type=profile.preferred_hook_type,
        hook_confidence=profile.hook_confidence,
        ideal_duration_min=profile.ideal_duration_min,
        ideal_duration_max=profile.ideal_duration_max,
        cta_timing_pct=profile.cta_timing_pct,
        pacing_style=profile.pacing_style,
        intro_style=profile.intro_style,
        emotional_intensity=profile.emotional_intensity,
        scripts_generated=profile.scripts_generated,
        learning_cycles=profile.learning_cycles,
        last_refreshed_at=profile.last_refreshed_at,
        created_at=profile.created_at,
        performance_signals=profile.performance_signals,
        script_parameters=profile.script_parameters,
        adaptive_parameters=_params_to_out(params),
    )


# ── GET /adaptive/channels/{channel_id}/memory ───────────────────────────────

@router.get("/channels/{channel_id}/memory", response_model=ChannelMemoryOut)
async def channel_memory(channel_id: str, db: AsyncSession = Depends(get_db)):
    """Return the channel's learning memory — aggregated signals and patterns."""
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    summary = await performance_memory.summarise_memory(channel_id, db)

    return ChannelMemoryOut(
        channel_id=channel_id,
        platform=platform,
        total_signals=summary["total_signals"],
        signals_by_type=summary["signals_by_type"],
        recent_signals=[
            LearningSignalOut(
                id=s["id"],
                signal_type=s["signal_type"],
                signal_value=s["signal_value"],
                context=s["context"],
                recorded_at=s["recorded_at"],
            )
            for s in summary["recent_signals"]
        ],
        best_hook=summary["best_hook"],
        best_duration=summary["best_duration"],
        avg_viral_score=summary["avg_viral_score"],
    )


# ── GET /adaptive/channels/{channel_id}/optimization-history ─────────────────

@router.get("/channels/{channel_id}/optimization-history", response_model=OptimizationHistoryOut)
async def optimization_history(
    channel_id: str,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Return the recommendation session history (the learning pipeline audit trail)."""
    await _channel_or_404(channel_id, db)

    r = await db.execute(
        select(RecommendationSession)
        .where(RecommendationSession.channel_id == channel_id)
        .order_by(desc(RecommendationSession.generated_at))
        .limit(limit)
    )
    sessions = r.scalars().all()

    total_r = await db.execute(
        select(func.count())
        .where(RecommendationSession.channel_id == channel_id)
    )
    total = total_r.scalar() or 0

    return OptimizationHistoryOut(
        channel_id=channel_id,
        platform=_platform_str(await _channel_or_404(channel_id, db)),
        total=total,
        history=[
            OptimizationHistoryEntry(
                session_id=s.id,
                generated_at=s.generated_at,
                recommendation_count=s.recommendation_count,
                context_summary=s.context_summary,
            )
            for s in sessions
        ],
    )


# ── POST /adaptive/channels/{channel_id}/refresh-learning ────────────────────

@router.post("/channels/{channel_id}/refresh-learning", response_model=RefreshLearningOut)
async def refresh_learning(channel_id: str, db: AsyncSession = Depends(get_db)):
    """
    Trigger a full learning refresh:
      1. Harvest new signals from analytics/intelligence data
      2. Rebuild adaptive parameters from all signals
      3. Persist updated profile
    """
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    profile = await performance_memory.get_or_create_profile(channel_id, platform, db)
    old_profile_dict = {
        "preferred_hook_type": profile.preferred_hook_type,
        "pacing_style":        profile.pacing_style,
        "cta_timing_pct":      profile.cta_timing_pct,
    }

    # Step 1: harvest signals from existing analytics/intelligence data
    signals_added = await _harvest_signals(channel, platform, db)

    # Step 2: load all signals and rebuild params
    signals = await performance_memory.get_channel_signals(channel_id, db)
    params = adaptive_script_engine.build(
        signals=signals,
        platform=platform,
        channel_id=channel_id,
        ideal_duration_min=profile.ideal_duration_min,
        ideal_duration_max=profile.ideal_duration_max,
    )

    # Step 3: persist
    summary = adaptive_script_engine.build_refresh_summary(old_profile_dict, params)
    await performance_memory.update_profile(
        profile=profile,
        hook_style=params.hook_style,
        hook_confidence=params.hook_confidence,
        pacing_style=params.pacing_style,
        intro_style=params.intro_style,
        emotional_intensity=params.emotional_intensity,
        cta_timing_pct=params.cta_timing_pct,
        ideal_duration_min=profile.ideal_duration_min,
        ideal_duration_max=profile.ideal_duration_max,
        script_parameters=params.to_dict(),
        performance_signals={"signal_count": len(signals), "changes": summary["changes"]},
        db=db,
    )

    msg = (
        f"Learning refreshed. {signals_added} new signals harvested. "
        f"{summary['total_changes']} parameter(s) updated."
        if summary["total_changes"]
        else f"Learning refreshed. {signals_added} new signals harvested. Profile is stable."
    )

    logger.info(
        "[Adaptive] refresh complete | channel=%s signals_added=%d changes=%d",
        channel_id, signals_added, summary["total_changes"],
    )

    return RefreshLearningOut(
        channel_id=channel_id,
        platform=platform,
        signals_processed=len(signals),
        profile_updated=summary["total_changes"] > 0,
        new_hook=params.hook_style,
        new_pacing=params.pacing_style,
        new_cta_timing=params.cta_timing_pct,
        learning_cycles=profile.learning_cycles,
        message=msg,
    )


# ── GET /adaptive/videos/{video_id}/adaptation-analysis ──────────────────────

@router.get("/videos/{video_id}/adaptation-analysis", response_model=AdaptationAnalysisOut)
async def adaptation_analysis(video_id: str, db: AsyncSession = Depends(get_db)):
    """
    Analyse how a specific video's performance maps to the adaptive learning system.
    Records new signals from this video and returns a diagnostic summary.
    """
    v_r = await db.execute(select(SocialVideo).where(SocialVideo.id == video_id))
    video = v_r.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    ch_r = await db.execute(select(SocialChannel).where(SocialChannel.id == video.channel_id))
    channel = ch_r.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    platform = _platform_str(channel)

    insights: List[str] = []
    signals_recorded = 0

    # Hook type detection
    hook_type_used = None
    hook_performance_label = None
    if video.title:
        from app.services.intelligence.hook_analyzer import analyze as detect_hook, _HOOK_BASELINE
        ha = detect_hook(title=video.title, description=video.description or "")
        hook_type_used = ha.primary_hook
        insights.append(f"Hook type detected: '{hook_type_used}'.")

        # Early retention
        max_r = await db.execute(
            select(func.max(RetentionSnapshot.collected_at))
            .where(RetentionSnapshot.video_id == video_id)
        )
        max_ts = max_r.scalar()
        if max_ts:
            pt_r = await db.execute(
                select(RetentionSnapshot)
                .where(
                    RetentionSnapshot.video_id == video_id,
                    RetentionSnapshot.collected_at == max_ts,
                    RetentionSnapshot.timestamp_second <= 30,
                )
                .order_by(desc(RetentionSnapshot.timestamp_second))
                .limit(1)
            )
            pt = pt_r.scalar_one_or_none()
            if pt:
                baseline = _HOOK_BASELINE.get(hook_type_used, 55.0)
                delta = pt.retention_percentage - baseline
                hook_performance_label = "above_baseline" if delta > 0 else "below_baseline"
                insights.append(
                    f"Hook early retention: {pt.retention_percentage:.1f}% "
                    f"({'+'if delta>=0 else ''}{delta:.1f}% vs baseline)."
                )
                await performance_memory.record_signal(
                    channel_id=video.channel_id,
                    platform=platform,
                    signal_type="hook_performance",
                    signal_value=pt.retention_percentage,
                    context={"hook_type": hook_type_used},
                    video_id=video_id,
                    db=db,
                )
                signals_recorded += 1

    # Viral score
    vs_r = await db.execute(
        select(ViralScore)
        .where(ViralScore.video_id == video_id)
        .order_by(desc(ViralScore.computed_at))
        .limit(1)
    )
    vs = vs_r.scalar_one_or_none()
    retention_quality = None
    engagement_quality = None
    cta_effectiveness = None

    if vs:
        insights.append(f"Viral score: {vs.viral_score:.0f}/100 ({vs.classification}).")
        for f_dict in (vs.factors or []):
            fname = f_dict.get("name", "")
            fpct  = f_dict.get("pct", 0)
            if fname == "retention_quality":
                retention_quality = "strong" if fpct >= 60 else "weak"
            elif fname == "engagement_rate":
                engagement_quality = "strong" if fpct >= 60 else "weak"
        if vs.weakest_factors:
            insights.append(f"Weakest factors: {', '.join(vs.weakest_factors)}.")

    # CTA effectiveness (late_cta_exit pattern)
    pat_r = await db.execute(
        select(ViralPattern)
        .where(
            ViralPattern.video_id == video_id,
            ViralPattern.pattern_type == "late_cta_exit",
        )
        .limit(1)
    )
    pat = pat_r.scalar_one_or_none()
    if pat:
        cta_effectiveness = "late_exit_detected"
        insights.append("Late CTA exit detected — audience left before CTA. Move CTA earlier.")
    else:
        cta_effectiveness = "no_exit_detected"

    # Adaptation impact
    if signals_recorded > 0:
        adaptation_impact = f"{signals_recorded} new signal(s) recorded — adaptive profile will improve on next refresh."
    else:
        adaptation_impact = "No new signals recorded — run /refresh-learning to harvest data."

    return AdaptationAnalysisOut(
        video_id=video_id,
        channel_id=video.channel_id,
        platform=platform,
        hook_type_used=hook_type_used,
        hook_performance=hook_performance_label,
        retention_quality=retention_quality,
        engagement_quality=engagement_quality,
        cta_effectiveness=cta_effectiveness,
        adaptation_impact=adaptation_impact,
        signals_recorded=signals_recorded,
        insights=insights,
    )
