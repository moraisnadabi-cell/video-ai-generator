"""
Autonomous Strategic Planning Layer — API routes (Phase 10).

GET  /strategy/channels/{channel_id}/plan
GET  /strategy/channels/{channel_id}/goals
GET  /strategy/channels/{channel_id}/campaigns
GET  /strategy/channels/{channel_id}/opportunities
GET  /strategy/channels/{channel_id}/growth-sequence
POST /strategy/channels/{channel_id}/generate-plan
GET  /strategy/channels/{channel_id}/memory-graph
GET  /strategy/channels/{channel_id}/consensus

Safety:
  - All outputs advisory only — no auto-publishing
  - Pure engines: no side-effects in service calls
  - Confidence levels attached to every response
  - Human-in-the-loop: generate-plan requires explicit POST
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.social.channel import SocialChannel
from app.models.social.video import SocialVideo
from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.strategy.plans import (
    CampaignPlanRecord,
    GrowthSequenceRecord,
    OpportunityRankingRecord,
    StrategicGoalSet,
    StrategicMemoryGraphRecord,
    StrategicPlan,
)
from app.schemas.strategy.responses import (
    CampaignOut,
    CampaignPlanOut,
    CampaignVideoOut,
    GoalSetOut,
    GraphEdgeOut,
    GraphNodeOut,
    GrowthSequenceOut,
    InitiativeOut,
    MemoryGraphOut,
    OpportunityOut,
    OpportunityRankingOut,
    SequenceStepOut,
    StrategicGoalOut,
    StrategicPlanOut,
    StrategyConsensusOut,
)
from app.services.strategy import (
    campaign_architect,
    goal_engine,
    growth_sequencer,
    memory_graph,
    opportunity_prioritizer,
    strategic_planner,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/strategy", tags=["Autonomous Strategy"])

_DEFAULT_HORIZON = 30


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


async def _fetch_performances(
    channel_id: str,
    db: AsyncSession,
    limit: int = 50,
) -> List[Dict[str, Any]]:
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
        performances.append({
            "video_id":         video.id,
            "title":            video.title or "",
            "published_at":     video.published_at,
            "duration_seconds": video.duration_seconds,
            "views":            snap.views            if snap else None,
            "completion_rate":  snap.completion_rate  if snap else None,
            "engagement_rate":  snap.engagement_rate  if snap else None,
            "viral_score":      None,
            "hook_type":        None,
        })
    return performances


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Serializers ───────────────────────────────────────────────────────────────

def _plan_to_out(plan) -> StrategicPlanOut:
    return StrategicPlanOut(
        channel_id=plan.channel_id,
        platform=plan.platform,
        horizon_days=plan.horizon_days,
        horizon_label=plan.horizon_label,
        initiatives=[
            InitiativeOut(
                initiative_id=i.initiative_id,
                title=i.title,
                description=i.description,
                horizon_days=i.horizon_days,
                priority=i.priority,
                confidence=i.confidence,
                expected_impact=i.expected_impact,
                risk_level=i.risk_level,
                action_steps=i.action_steps,
                success_metric=i.success_metric,
            )
            for i in plan.initiatives
        ],
        risk_stance=plan.risk_stance,
        overall_direction=plan.overall_direction,
        anti_overoptimization=plan.anti_overoptimization,
        critical_initiatives_count=len(plan.critical_initiatives()),
        data_quality=plan.data_quality,
        confidence=plan.confidence,
        explanation=plan.explanation,
        generated_at=_now(),
    )


def _goals_to_out(gs) -> GoalSetOut:
    return GoalSetOut(
        channel_id=gs.channel_id,
        platform=gs.platform,
        horizon_days=gs.horizon_days,
        goals=[
            StrategicGoalOut(
                goal_id=g.goal_id,
                goal_type=g.goal_type,
                title=g.title,
                description=g.description,
                target_value=g.target_value,
                current_value=g.current_value,
                unit=g.unit,
                horizon_days=g.horizon_days,
                achievement_probability=g.achievement_probability,
                confidence=g.confidence,
                progress_pct=g.progress_pct,
                status=g.status,
                kpi_metric=g.kpi_metric,
                explanation=g.explanation,
            )
            for g in gs.goals
        ],
        goals_on_track=gs.goals_on_track,
        goals_at_risk=gs.goals_at_risk,
        goals_off_track=gs.goals_off_track,
        overall_achievement_probability=gs.overall_achievement_probability,
        confidence=gs.confidence,
        data_quality=gs.data_quality,
        explanation=gs.explanation,
        generated_at=_now(),
    )


def _campaign_to_out(cp) -> CampaignPlanOut:
    return CampaignPlanOut(
        channel_id=cp.channel_id,
        platform=cp.platform,
        horizon_days=cp.horizon_days,
        campaigns=[
            CampaignOut(
                campaign_id=c.campaign_id,
                name=c.name,
                theme=c.theme,
                objective=c.objective,
                platform=c.platform,
                video_count=c.video_count,
                duration_days=c.duration_days,
                videos=[
                    CampaignVideoOut(
                        sequence_position=v.sequence_position,
                        theme=v.theme,
                        hook_style=v.hook_style,
                        cta_type=v.cta_type,
                        duration_target_seconds=v.duration_target_seconds,
                        notes=v.notes,
                    )
                    for v in c.videos
                ],
                hook_rotation_schedule=c.hook_rotation_schedule,
                novelty_score=c.novelty_score,
                expected_completion_boost=c.expected_completion_boost,
                confidence=c.confidence,
                notes=c.notes,
            )
            for c in cp.campaigns
        ],
        total_videos_planned=cp.total_videos_planned,
        diversity_index=cp.diversity_index,
        confidence=cp.confidence,
        data_quality=cp.data_quality,
        explanation=cp.explanation,
        generated_at=_now(),
    )


def _opps_to_out(rank) -> OpportunityRankingOut:
    def _op(o) -> OpportunityOut:
        return OpportunityOut(
            opportunity_id=o.opportunity_id,
            title=o.title,
            category=o.category,
            description=o.description,
            leverage_score=o.leverage_score,
            confidence=o.confidence,
            effort_level=o.effort_level,
            time_to_impact_days=o.time_to_impact_days,
            risk_level=o.risk_level,
            signal_strength=o.signal_strength,
            action=o.action,
            why_now=o.why_now,
        )

    return OpportunityRankingOut(
        channel_id=rank.channel_id,
        platform=rank.platform,
        opportunities=[_op(o) for o in rank.opportunities],
        high_confidence=[_op(o) for o in rank.high_confidence_opportunities()],
        top_opportunity=rank.top_opportunity,
        highest_leverage_category=rank.highest_leverage_category,
        overall_confidence=rank.overall_confidence,
        data_quality=rank.data_quality,
        explanation=rank.explanation,
        generated_at=_now(),
    )


def _seq_to_out(seq) -> GrowthSequenceOut:
    return GrowthSequenceOut(
        channel_id=seq.channel_id,
        platform=seq.platform,
        horizon_days=seq.horizon_days,
        steps=[
            SequenceStepOut(
                step_number=s.step_number,
                phase=s.phase,
                action=s.action,
                rationale=s.rationale,
                dependencies=s.dependencies,
                estimated_duration_days=s.estimated_duration_days,
                risk_level=s.risk_level,
                confidence=s.confidence,
                blocking=s.blocking,
            )
            for s in seq.steps
        ],
        active_phase=seq.active_phase,
        total_duration_days=seq.total_duration_days,
        parallel_steps=seq.parallel_steps,
        confidence=seq.confidence,
        data_quality=seq.data_quality,
        explanation=seq.explanation,
        generated_at=_now(),
    )


def _graph_to_out(mg) -> MemoryGraphOut:
    return MemoryGraphOut(
        channel_id=mg.channel_id,
        platform=mg.platform,
        nodes=[
            GraphNodeOut(
                node_id=n.node_id,
                node_type=n.node_type,
                label=n.label,
                attributes=n.attributes,
                confidence=n.confidence,
                frequency=n.frequency,
            )
            for n in mg.nodes
        ],
        edges=[
            GraphEdgeOut(
                source_id=e.source_id,
                target_id=e.target_id,
                edge_type=e.edge_type,
                weight=e.weight,
                confidence=e.confidence,
                evidence=e.evidence,
            )
            for e in mg.edges
        ],
        dominant_pattern=mg.dominant_pattern,
        conflict_count=mg.conflict_count,
        amplification_count=mg.amplification_count,
        graph_density=mg.graph_density,
        confidence=mg.confidence,
        data_quality=mg.data_quality,
        explanation=mg.explanation,
        generated_at=_now(),
    )


# ── GET /plan ─────────────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/plan",
    response_model=StrategicPlanOut,
    summary="Latest strategic plan (cached or freshly generated)",
)
async def get_strategic_plan(
    channel_id: str,
    horizon_days: int = Query(_DEFAULT_HORIZON, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> StrategicPlanOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = strategic_planner.plan(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
    )

    record = StrategicPlan(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        initiatives=[i.to_dict() for i in result.initiatives],
        risk_stance=result.risk_stance,
        overall_direction=result.overall_direction,
        anti_overoptimization=int(result.anti_overoptimization),
        data_quality=result.data_quality,
        confidence=result.confidence,
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(record)
    await db.commit()

    return _plan_to_out(result)


# ── GET /goals ────────────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/goals",
    response_model=GoalSetOut,
    summary="Strategic KPI goals with achievement probabilities",
)
async def get_goals(
    channel_id: str,
    horizon_days: int = Query(_DEFAULT_HORIZON, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> GoalSetOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = goal_engine.generate(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
    )

    record = StrategicGoalSet(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        goals=[g.to_dict() for g in result.goals],
        goals_on_track=result.goals_on_track,
        goals_at_risk=result.goals_at_risk,
        goals_off_track=result.goals_off_track,
        overall_achievement_probability=result.overall_achievement_probability,
        data_quality=result.data_quality,
        confidence=result.confidence,
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(record)
    await db.commit()

    return _goals_to_out(result)


# ── GET /campaigns ────────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/campaigns",
    response_model=CampaignPlanOut,
    summary="Coordinated content campaign plan",
)
async def get_campaigns(
    channel_id: str,
    horizon_days: int = Query(_DEFAULT_HORIZON, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> CampaignPlanOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = campaign_architect.design(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
    )

    record = CampaignPlanRecord(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        campaigns=[c.to_dict() for c in result.campaigns],
        total_videos_planned=result.total_videos_planned,
        diversity_index=result.diversity_index,
        data_quality=result.data_quality,
        confidence=result.confidence,
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(record)
    await db.commit()

    return _campaign_to_out(result)


# ── GET /opportunities ────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/opportunities",
    response_model=OpportunityRankingOut,
    summary="Prioritized growth opportunities ranked by leverage × confidence",
)
async def get_opportunities(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
) -> OpportunityRankingOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = opportunity_prioritizer.prioritize(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
    )

    record = OpportunityRankingRecord(
        channel_id=channel_id,
        platform=platform,
        opportunities=[o.to_dict() for o in result.opportunities],
        top_opportunity=result.top_opportunity,
        highest_leverage_category=result.highest_leverage_category,
        overall_confidence=result.overall_confidence,
        data_quality=result.data_quality,
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(record)
    await db.commit()

    return _opps_to_out(result)


# ── GET /growth-sequence ──────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/growth-sequence",
    response_model=GrowthSequenceOut,
    summary="Ordered growth phase sequence (stabilize → optimize → scale → diversify)",
)
async def get_growth_sequence(
    channel_id: str,
    horizon_days: int = Query(_DEFAULT_HORIZON, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> GrowthSequenceOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = growth_sequencer.sequence(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
    )

    record = GrowthSequenceRecord(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        steps=[s.to_dict() for s in result.steps],
        active_phase=result.active_phase,
        total_duration_days=result.total_duration_days,
        parallel_steps=result.parallel_steps,
        data_quality=result.data_quality,
        confidence=result.confidence,
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(record)
    await db.commit()

    return _seq_to_out(result)


# ── POST /generate-plan ───────────────────────────────────────────────────────

@router.post(
    "/channels/{channel_id}/generate-plan",
    response_model=StrategicPlanOut,
    summary="Force-generate a fresh strategic plan (ignores cache)",
)
async def generate_plan(
    channel_id: str,
    horizon_days: int = Query(_DEFAULT_HORIZON, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> StrategicPlanOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = strategic_planner.plan(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
    )

    record = StrategicPlan(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        initiatives=[i.to_dict() for i in result.initiatives],
        risk_stance=result.risk_stance,
        overall_direction=result.overall_direction,
        anti_overoptimization=int(result.anti_overoptimization),
        data_quality=result.data_quality,
        confidence=result.confidence,
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(record)
    await db.commit()

    logger.info("[Strategy] Fresh plan generated for channel=%s horizon=%d", channel_id, horizon_days)
    return _plan_to_out(result)


# ── GET /memory-graph ─────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/memory-graph",
    response_model=MemoryGraphOut,
    summary="Strategic memory graph — relationships between patterns, campaigns, and outcomes",
)
async def get_memory_graph(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
) -> MemoryGraphOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    result = memory_graph.build(
        video_performances=performances,
        channel_id=channel_id,
        platform=platform,
    )

    record = StrategicMemoryGraphRecord(
        channel_id=channel_id,
        platform=platform,
        nodes=[n.to_dict() for n in result.nodes],
        edges=[e.to_dict() for e in result.edges],
        dominant_pattern=result.dominant_pattern,
        conflict_count=result.conflict_count,
        amplification_count=result.amplification_count,
        graph_density=result.graph_density,
        data_quality=result.data_quality,
        confidence=result.confidence,
        explanation=result.explanation,
        raw_payload=result.to_dict(),
    )
    db.add(record)
    await db.commit()

    return _graph_to_out(result)


# ── GET /consensus ────────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}/consensus",
    response_model=StrategyConsensusOut,
    summary="Merged strategic consensus across all planning engines",
)
async def get_strategy_consensus(
    channel_id: str,
    horizon_days: int = Query(_DEFAULT_HORIZON, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> StrategyConsensusOut:
    ch = await _channel_or_404(channel_id, db)
    platform = _platform_str(ch)
    performances = await _fetch_performances(channel_id, db)

    loop = asyncio.get_event_loop()

    def _run_plan():
        return strategic_planner.plan(performances, channel_id, platform, horizon_days)

    def _run_goals():
        return goal_engine.generate(performances, channel_id, platform, horizon_days)

    def _run_campaigns():
        return campaign_architect.design(performances, channel_id, platform, horizon_days)

    def _run_opps():
        return opportunity_prioritizer.prioritize(performances, channel_id, platform)

    def _run_seq():
        return growth_sequencer.sequence(performances, channel_id, platform, horizon_days)

    def _run_graph():
        return memory_graph.build(performances, channel_id, platform)

    plan_r, goals_r, camps_r, opps_r, seq_r, graph_r = await asyncio.gather(
        loop.run_in_executor(None, _run_plan),
        loop.run_in_executor(None, _run_goals),
        loop.run_in_executor(None, _run_campaigns),
        loop.run_in_executor(None, _run_opps),
        loop.run_in_executor(None, _run_seq),
        loop.run_in_executor(None, _run_graph),
    )

    # Determine urgency from combined signals
    critical_count = sum(1 for i in plan_r.initiatives if i.priority == "critical")
    if critical_count >= 2 or plan_r.risk_stance == "conservative":
        urgency = "critical"
    elif critical_count == 1 or goals_r.goals_off_track > 0:
        urgency = "high"
    elif goals_r.goals_at_risk > goals_r.goals_on_track:
        urgency = "medium"
    else:
        urgency = "low"

    # Top recommendations: combine top opportunity action + top initiative actions
    recommendations: List[str] = []
    if opps_r.opportunities:
        top_op = opps_r.opportunities[0]
        recommendations.append(f"[{top_op.category.upper()}] {top_op.action}")
    for init in plan_r.initiatives[:2]:
        if init.action_steps:
            recommendations.append(f"[{init.priority.upper()}] {init.action_steps[0]}")
    if seq_r.steps:
        recommendations.append(f"[SEQUENCE] {seq_r.steps[0].action}")

    return StrategyConsensusOut(
        channel_id=channel_id,
        platform=platform,
        horizon_days=horizon_days,
        overall_direction=plan_r.overall_direction,
        risk_stance=plan_r.risk_stance,
        active_phase=seq_r.active_phase,
        top_opportunity=opps_r.top_opportunity,
        overall_plan_confidence=plan_r.confidence,
        overall_goal_probability=goals_r.overall_achievement_probability,
        strategy_urgency=urgency,
        initiatives_count=len(plan_r.initiatives),
        goals_on_track=goals_r.goals_on_track,
        goals_at_risk=goals_r.goals_at_risk,
        goals_off_track=goals_r.goals_off_track,
        campaigns_planned=len(camps_r.campaigns),
        sequence_steps=len(seq_r.steps),
        graph_nodes=len(graph_r.nodes),
        graph_edges=len(graph_r.edges),
        top_recommendations=recommendations[:5],
        data_quality=plan_r.data_quality,
        generated_at=_now(),
    )
