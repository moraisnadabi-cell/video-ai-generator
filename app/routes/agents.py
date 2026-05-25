"""
Multi-Agent Creator Operating System — API routes.

GET  /agents/channels/{channel_id}/consensus
GET  /agents/channels/{channel_id}/observations
GET  /agents/channels/{channel_id}/strategy-votes
GET  /agents/channels/{channel_id}/conflicts
POST /agents/channels/{channel_id}/run-analysis

Safety:
  - All agents read-only (no auto-publishing, no profile mutation without approval)
  - Consensus is advisory — all actions require human execution
  - run-analysis is idempotent and side-effect free on the channel's content
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.agents.memory import AgentAnalysisRun, AgentConflict, AgentObservation
from app.models.social.channel import SocialChannel
from app.schemas.agents.responses import (
    AgentOutputOut,
    AgentRecommendationOut,
    ConflictOut,
    ConflictsOut,
    ConsensusOut,
    ObservationsOut,
    RunAnalysisRequest,
    StrategyVotesOut,
    VoteOut,
)
from app.services.agents import orchestrator

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agents", tags=["Multi-Agent Intelligence"])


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


async def _latest_run(channel_id: str, db: AsyncSession) -> Optional[AgentAnalysisRun]:
    r = await db.execute(
        select(AgentAnalysisRun)
        .where(AgentAnalysisRun.channel_id == channel_id,
               AgentAnalysisRun.status == "completed")
        .order_by(desc(AgentAnalysisRun.created_at))
        .limit(1)
    )
    return r.scalar_one_or_none()


def _consensus_summary_to_out(
    channel_id: str,
    platform: str,
    run_id: str,
    summary: Dict[str, Any],
    generated_at: datetime,
) -> ConsensusOut:
    top_recs = [
        AgentRecommendationOut(**r)
        for r in (summary.get("top_recommendations") or [])
    ]
    conflicts = [
        ConflictOut(**c)
        for c in (summary.get("conflicts") or [])
    ]
    votes = [
        VoteOut(**v)
        for v in (summary.get("strategy_votes") or [])
    ]
    return ConsensusOut(
        channel_id=channel_id,
        platform=platform,
        analysis_run_id=run_id,
        top_recommendations=top_recs,
        conflicts=conflicts,
        strategy_votes=votes,
        consensus_confidence=summary.get("consensus_confidence", 0.0),
        strategic_direction=summary.get("strategic_direction", "maintain"),
        priority_actions=summary.get("priority_actions", []),
        agent_agreement_score=summary.get("agent_agreement_score", 0.0),
        agents_ran=summary.get("agents_ran", []),
        insights=summary.get("insights", []),
        generated_at=generated_at,
    )


# ── POST /agents/channels/{channel_id}/run-analysis ──────────────────────────

@router.post(
    "/channels/{channel_id}/run-analysis",
    response_model=ConsensusOut,
    summary="Run all 7 agents and return consensus recommendations",
)
async def run_analysis(
    channel_id: str,
    body: RunAnalysisRequest = ...,
    db: AsyncSession = Depends(get_db),
):
    """
    Dispatches all specialized agents in parallel, runs consensus engine,
    persists memory records, and returns the consensus result.

    Safe to call multiple times — creates a new analysis run each time.
    Does NOT modify any content or adaptive profiles.
    """
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)
    now      = datetime.now(timezone.utc)

    consensus = await orchestrator.run_analysis(
        channel_id=channel_id,
        platform=platform,
        db=db,
    )

    # Fetch the persisted run_id
    run = await _latest_run(channel_id, db)
    run_id = run.id if run else "unknown"

    return _consensus_summary_to_out(
        channel_id, platform, run_id, consensus.to_dict(), now
    )


# ── GET /agents/channels/{channel_id}/consensus ───────────────────────────────

@router.get(
    "/channels/{channel_id}/consensus",
    response_model=ConsensusOut,
    summary="Get the latest consensus from stored agent analysis",
)
async def get_consensus(channel_id: str, db: AsyncSession = Depends(get_db)):
    """
    Returns the most recent stored consensus.
    Call POST /run-analysis first if no analysis exists.
    """
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    run = await _latest_run(channel_id, db)
    if not run:
        raise HTTPException(
            status_code=404,
            detail="No analysis found. Call POST /agents/channels/{channel_id}/run-analysis first.",
        )

    return _consensus_summary_to_out(
        channel_id, platform, run.id, run.consensus_summary or {}, run.completed_at or run.created_at
    )


# ── GET /agents/channels/{channel_id}/observations ───────────────────────────

@router.get(
    "/channels/{channel_id}/observations",
    response_model=ObservationsOut,
    summary="Get per-agent observations from the latest analysis run",
)
async def get_observations(channel_id: str, db: AsyncSession = Depends(get_db)):
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    run = await _latest_run(channel_id, db)
    if not run:
        raise HTTPException(status_code=404, detail="No analysis found.")

    obs_r = await db.execute(
        select(AgentObservation)
        .where(AgentObservation.run_id == run.id)
        .order_by(AgentObservation.created_at)
    )
    observations = list(obs_r.scalars().all())

    agent_outs = [
        AgentOutputOut(
            agent_name=o.agent_name,
            agent_type=o.agent_type,
            observations=o.observations or [],
            recommendations=[
                AgentRecommendationOut(**r) for r in (o.recommendations or [])
            ],
            confidence=o.confidence,
            priority=o.priority,
        )
        for o in observations
    ]

    return ObservationsOut(
        channel_id=channel_id,
        platform=platform,
        analysis_run_id=run.id,
        agent_outputs=agent_outs,
        generated_at=run.completed_at or run.created_at,
    )


# ── GET /agents/channels/{channel_id}/strategy-votes ─────────────────────────

@router.get(
    "/channels/{channel_id}/strategy-votes",
    response_model=StrategyVotesOut,
    summary="Get how each agent voted on strategic dimensions",
)
async def get_strategy_votes(channel_id: str, db: AsyncSession = Depends(get_db)):
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    run = await _latest_run(channel_id, db)
    if not run:
        raise HTTPException(status_code=404, detail="No analysis found.")

    summary = run.consensus_summary or {}
    votes   = [VoteOut(**v) for v in (summary.get("strategy_votes") or [])]

    return StrategyVotesOut(
        channel_id=channel_id,
        platform=platform,
        analysis_run_id=run.id,
        votes=votes,
        generated_at=run.completed_at or run.created_at,
    )


# ── GET /agents/channels/{channel_id}/conflicts ───────────────────────────────

@router.get(
    "/channels/{channel_id}/conflicts",
    response_model=ConflictsOut,
    summary="Get conflicts detected between agents in the latest analysis",
)
async def get_conflicts(channel_id: str, db: AsyncSession = Depends(get_db)):
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    run = await _latest_run(channel_id, db)
    if not run:
        raise HTTPException(status_code=404, detail="No analysis found.")

    conf_r = await db.execute(
        select(AgentConflict)
        .where(AgentConflict.run_id == run.id)
        .order_by(AgentConflict.created_at)
    )
    conflicts = list(conf_r.scalars().all())

    return ConflictsOut(
        channel_id=channel_id,
        platform=platform,
        analysis_run_id=run.id,
        total=len(conflicts),
        conflicts=[
            ConflictOut(
                dimension=c.dimension,
                agents_in_conflict=c.agents_in_conflict or [],
                competing_values=c.competing_values or {},
                resolution=c.resolution,
                resolution_confidence=c.resolution_confidence,
                description=c.description,
            )
            for c in conflicts
        ],
        generated_at=run.completed_at or run.created_at,
    )
