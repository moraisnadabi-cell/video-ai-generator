"""
Agent Orchestrator.

Coordinates all specialized agents:
  1. Pre-fetches data from DB into an OrchestrationContext
  2. Dispatches all 7 agents concurrently
  3. Runs consensus engine
  4. Persists AgentAnalysisRun, AgentObservation, AgentConflict records
  5. Returns ConsensusResult

Has DB access.
"""
from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agents.memory import AgentAnalysisRun, AgentConflict, AgentObservation
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.analytics.retention import RetentionSnapshot
from app.models.adaptive.channel_profile import AdaptiveChannelProfile
from app.models.execution.experiment import Experiment, ExperimentVariant
from app.models.execution.optimization import PromotedPattern
from app.models.intelligence.viral_score import ViralScore
from app.models.social.video import SocialVideo
from app.services.agents.base_agent import AgentOutput, OrchestrationContext
from app.services.agents import (
    hook_agent,
    retention_agent,
    cta_agent,
    strategy_agent,
    trend_agent,
    experiment_agent,
    platform_agent,
    consensus_engine,
)
from app.services.agents.consensus_engine import ConsensusResult

logger = logging.getLogger(__name__)

_ALL_AGENTS = [
    hook_agent,
    retention_agent,
    cta_agent,
    strategy_agent,
    trend_agent,
    experiment_agent,
    platform_agent,
]


# ── Data builders ─────────────────────────────────────────────────────────────

async def _build_video_performances(
    channel_id: str, db: AsyncSession, limit: int = 50
) -> List[Dict[str, Any]]:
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
        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == video.id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()

        vs_r = await db.execute(
            select(ViralScore)
            .where(ViralScore.video_id == video.id)
            .order_by(desc(ViralScore.computed_at))
            .limit(1)
        )
        vs = vs_r.scalar_one_or_none()

        hook_type = "unknown"
        if video.title:
            try:
                ha = detect_hook(title=video.title, description=video.description or "")
                hook_type = ha.primary_hook
            except Exception:
                pass

        performances.append({
            "video_id":         video.id,
            "title":            video.title or "",
            "published_at":     video.published_at,
            "duration_seconds": video.duration_seconds,
            "hook_type":        hook_type,
            "viral_score":      vs.viral_score if vs else None,
            "views":            snap.views if snap else None,
            "completion_rate":  snap.completion_rate if snap else None,
            "engagement_rate":  snap.engagement_rate if snap else None,
        })
    return [p for p in performances if p["viral_score"] is not None or p["views"] is not None]


async def _build_retention_data(channel_id: str, db: AsyncSession) -> List[Dict[str, Any]]:
    vids_r = await db.execute(
        select(SocialVideo)
        .where(SocialVideo.channel_id == channel_id)
        .order_by(desc(SocialVideo.published_at))
        .limit(30)
    )
    videos = list(vids_r.scalars().all())

    result: List[Dict[str, Any]] = []
    for video in videos:
        max_r = await db.execute(
            select(func.max(RetentionSnapshot.collected_at))
            .where(RetentionSnapshot.video_id == video.id)
        )
        max_ts = max_r.scalar()
        if not max_ts:
            continue

        pts_r = await db.execute(
            select(RetentionSnapshot)
            .where(
                RetentionSnapshot.video_id == video.id,
                RetentionSnapshot.collected_at == max_ts,
            )
            .order_by(RetentionSnapshot.timestamp_second)
        )
        pts = list(pts_r.scalars().all())
        if not pts:
            continue

        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == video.id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()

        result.append({
            "video_id":       video.id,
            "completion_rate": snap.completion_rate if snap else None,
            "curves": [
                {"second": p.timestamp_second, "pct": p.retention_percentage}
                for p in pts
            ],
        })
    return result


async def _build_experiment_context(channel_id: str, db: AsyncSession) -> List[Dict[str, Any]]:
    exps_r = await db.execute(
        select(Experiment)
        .where(Experiment.channel_id == channel_id)
        .order_by(desc(Experiment.created_at))
        .limit(20)
    )
    experiments = list(exps_r.scalars().all())
    result: List[Dict[str, Any]] = []
    for exp in experiments:
        result.append({
            "id":                  exp.id,
            "topic":               exp.topic,
            "experiment_type":     exp.experiment_type,
            "status":              exp.status,
            "requires_approval":   exp.requires_approval,
            "approved":            exp.approved,
            "winner_variant_tag":  exp.winner_variant_tag,
            "winner_confidence":   exp.winner_confidence,
        })
    return result


async def _build_promoted_patterns(channel_id: str, db: AsyncSession) -> List[Dict[str, Any]]:
    r = await db.execute(
        select(PromotedPattern)
        .where(PromotedPattern.channel_id == channel_id, PromotedPattern.is_active.is_(True))
        .order_by(desc(PromotedPattern.promotion_score))
        .limit(20)
    )
    patterns = list(r.scalars().all())
    return [
        {
            "pattern_type":   p.pattern_type,
            "pattern_value":  p.pattern_value,
            "confidence":     p.confidence,
            "promotion_score": p.promotion_score,
        }
        for p in patterns
    ]


async def _build_channel_profile(channel_id: str, db: AsyncSession) -> Dict[str, Any]:
    r = await db.execute(
        select(AdaptiveChannelProfile)
        .where(AdaptiveChannelProfile.channel_id == channel_id)
    )
    profile = r.scalar_one_or_none()
    if not profile:
        return {}
    return {
        "preferred_hook_type": profile.preferred_hook_type,
        "hook_confidence":     profile.hook_confidence,
        "pacing_style":        profile.pacing_style,
        "emotional_intensity": profile.emotional_intensity,
        "cta_timing_pct":      profile.cta_timing_pct,
        "ideal_duration_min":  profile.ideal_duration_min,
        "ideal_duration_max":  profile.ideal_duration_max,
        "intro_style":         profile.intro_style,
    }


# ── Main orchestration function ───────────────────────────────────────────────

async def run_analysis(
    channel_id: str,
    platform: str,
    db: AsyncSession,
) -> ConsensusResult:
    """
    Full multi-agent analysis for a channel.
    Persists results to agent memory tables and returns ConsensusResult.
    """
    # Create analysis run record
    run_record = AgentAnalysisRun(
        channel_id=channel_id,
        platform=platform,
        status="running",
        agents_ran=[a.__name__.split(".")[-1] for a in _ALL_AGENTS],
    )
    db.add(run_record)
    await db.flush()

    try:
        # Build context (all DB fetching here)
        ctx = OrchestrationContext(
            channel_id=channel_id,
            platform=platform,
            video_performances=await _build_video_performances(channel_id, db),
            retention_data=await _build_retention_data(channel_id, db),
            channel_profile=await _build_channel_profile(channel_id, db),
            active_experiments=await _build_experiment_context(channel_id, db),
            promoted_patterns=await _build_promoted_patterns(channel_id, db),
        )

        # Dispatch all agents concurrently (they are sync but CPU-light)
        outputs: List[AgentOutput] = await asyncio.gather(*[
            asyncio.to_thread(agent.run, ctx) for agent in _ALL_AGENTS
        ])

        # Consensus
        consensus = consensus_engine.aggregate(list(outputs))

        # Persist observations
        for out in outputs:
            obs = AgentObservation(
                run_id=run_record.id,
                channel_id=channel_id,
                agent_name=out.agent_name,
                agent_type=out.agent_type,
                observations=out.observations,
                recommendations=[r.to_dict() for r in out.recommendations],
                confidence=out.confidence,
                priority=out.priority,
            )
            db.add(obs)

        # Persist conflicts
        for conflict in consensus.conflicts:
            c = AgentConflict(
                run_id=run_record.id,
                channel_id=channel_id,
                dimension=conflict.dimension,
                agents_in_conflict=conflict.agents_in_conflict,
                competing_values=conflict.competing_values,
                resolution=conflict.resolution,
                resolution_confidence=conflict.resolution_confidence,
                description=conflict.description,
            )
            db.add(c)

        # Update run record
        run_record.agents_ran            = consensus.agents_ran
        run_record.total_recommendations = sum(len(o.recommendations) for o in outputs)
        run_record.total_conflicts       = len(consensus.conflicts)
        run_record.consensus_confidence  = consensus.consensus_confidence
        run_record.strategic_direction   = consensus.strategic_direction
        run_record.agent_agreement_score = consensus.agent_agreement_score
        run_record.consensus_summary     = consensus.to_dict()
        run_record.status                = "completed"
        run_record.completed_at          = datetime.now(timezone.utc)

        await db.commit()

        logger.info(
            "[Orchestrator] channel=%s agents=%d recs=%d conflicts=%d direction=%s",
            channel_id, len(outputs), run_record.total_recommendations,
            run_record.total_conflicts, consensus.strategic_direction,
        )

        return consensus

    except Exception as exc:
        run_record.status = "failed"
        run_record.consensus_summary = {"error": str(exc)}
        await db.commit()
        logger.exception("[Orchestrator] channel=%s failed: %s", channel_id, exc)
        raise
