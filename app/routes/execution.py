"""
Autonomous Execution & Optimization Layer — API routes.

POST /execution/experiments/create
GET  /execution/experiments/{experiment_id}
GET  /execution/experiments/{experiment_id}/results
POST /execution/optimization/run
GET  /execution/promoted-patterns
POST /execution/generate-variants

Safety layer:
  - requires_approval flag blocks auto-promotion until creator approves
  - max 5 active experiments per channel
  - force flag on optimization/run requires explicit opt-in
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
from app.models.execution.experiment import Experiment, ExperimentVariant
from app.models.execution.optimization import OptimizationCycle, PromotedPattern
from app.models.social.channel import SocialChannel
from app.schemas.execution.requests import (
    ApproveExperimentRequest,
    CreateExperimentRequest,
    GenerateVariantsRequest,
    RunOptimizationRequest,
)
from app.schemas.execution.responses import (
    ExperimentOut,
    ExperimentResultsOut,
    GenerateVariantsOut,
    OptimizationRunOut,
    PromotedPatternOut,
    PromotedPatternsOut,
    VariantConfigOut,
    VariantResultOut,
    VariantScriptOut,
)
from app.services.execution import (
    experiment_runner,
    multi_variant_generator,
    optimization_loop,
    variant_generator,
    winner_selector,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/execution", tags=["Execution & Optimization"])

# Safety: max active experiments per channel
_MAX_ACTIVE_EXPERIMENTS = 5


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


async def _active_count(channel_id: str, db: AsyncSession) -> int:
    r = await db.execute(
        select(func.count())
        .select_from(Experiment)
        .where(
            Experiment.channel_id == channel_id,
            Experiment.status.in_(["created", "generating", "active", "analyzing"]),
        )
    )
    return r.scalar() or 0


def _variant_to_out(v: ExperimentVariant) -> VariantConfigOut:
    return VariantConfigOut(
        variant_tag=v.variant_tag,
        hook_style=v.hook_style,
        pacing_style=v.pacing_style,
        emotional_intensity=v.emotional_intensity,
        cta_timing_pct=v.cta_timing_pct,
        duration_target=v.duration_target,
        intro_style=v.intro_style,
        experiment_dimension=v.experiment_dimension,
        rationale=v.rationale,
    )


def _experiment_to_out(exp: Experiment, variants: List[ExperimentVariant]) -> ExperimentOut:
    return ExperimentOut(
        id=exp.id,
        channel_id=exp.channel_id,
        platform=exp.platform,
        topic=exp.topic,
        experiment_type=exp.experiment_type,
        hypothesis=exp.config.get("hypothesis", ""),
        status=exp.status,
        n_variants=exp.n_variants,
        requires_approval=exp.requires_approval,
        approved=exp.approved,
        created_at=exp.created_at,
        variants=[_variant_to_out(v) for v in variants],
    )


# ── POST /execution/experiments/create ───────────────────────────────────────

@router.post(
    "/experiments/create",
    response_model=ExperimentOut,
    summary="Create a controlled A/B experiment for a channel",
)
async def create_experiment(
    channel_id: str = Query(..., description="Channel to run the experiment for"),
    body: CreateExperimentRequest = ...,
    db: AsyncSession = Depends(get_db),
):
    """
    Creates an experiment with N variant configurations.
    No scripts are generated yet — call /generate-variants next.

    Safety: capped at 5 active experiments per channel.
    """
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    # Safety gate: experiment limit
    active = await _active_count(channel_id, db)
    if active >= _MAX_ACTIVE_EXPERIMENTS:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Channel already has {active} active experiment(s). "
                f"Complete or cancel existing ones before creating more "
                f"(max {_MAX_ACTIVE_EXPERIMENTS})."
            ),
        )

    # Load adaptive profile for current parameter state
    prof_r = await db.execute(
        select(AdaptiveChannelProfile)
        .where(AdaptiveChannelProfile.channel_id == channel_id)
    )
    profile = prof_r.scalar_one_or_none()
    current_profile: Dict[str, Any] = {}
    if profile:
        current_profile = {
            "preferred_hook_type": profile.preferred_hook_type,
            "hook_confidence":     profile.hook_confidence,
            "pacing_style":        profile.pacing_style,
            "emotional_intensity": profile.emotional_intensity,
            "cta_timing_pct":      profile.cta_timing_pct,
            "ideal_duration_min":  profile.ideal_duration_min,
            "ideal_duration_max":  profile.ideal_duration_max,
            "intro_style":         profile.intro_style,
        }

    # Generate variant configs
    variant_configs = variant_generator.generate(
        experiment_type=body.experiment_type,
        n_variants=body.n_variants,
        current_profile=current_profile,
        platform=platform,
        channel_id=channel_id,
    )

    # Build experiment metadata
    exp_cfg = experiment_runner.create(
        experiment_type=body.experiment_type,
        variants=variant_configs,
        platform=platform,
        channel_id=channel_id,
        requires_approval=body.requires_approval,
    )

    # Persist experiment
    experiment = Experiment(
        channel_id=channel_id,
        platform=platform,
        topic=body.topic,
        hypothesis=exp_cfg.hypothesis,
        experiment_type=body.experiment_type,
        n_variants=len(variant_configs),
        requires_approval=body.requires_approval,
        status="created",
        config={
            "hypothesis":            exp_cfg.hypothesis,
            "primary_metric":        exp_cfg.primary_metric,
            "expected_duration_days": exp_cfg.expected_duration_days,
            "min_views_to_conclude":  exp_cfg.min_views_to_conclude,
        },
    )
    db.add(experiment)
    await db.flush()   # populate experiment.id

    # Persist variants
    variant_rows: List[ExperimentVariant] = []
    for vc in variant_configs:
        vrow = ExperimentVariant(
            experiment_id=experiment.id,
            channel_id=channel_id,
            variant_tag=vc.variant_tag,
            hook_style=vc.hook_style,
            pacing_style=vc.pacing_style,
            emotional_intensity=vc.emotional_intensity,
            cta_timing_pct=vc.cta_timing_pct,
            duration_target=vc.duration_target,
            intro_style=vc.intro_style,
            experiment_dimension=vc.experiment_dimension,
            rationale=vc.rationale,
            config=vc.to_dict(),
        )
        db.add(vrow)
        variant_rows.append(vrow)

    await db.commit()

    logger.info(
        "[Execution] created experiment=%s channel=%s type=%s variants=%d",
        experiment.id, channel_id, body.experiment_type, len(variant_rows),
    )

    return _experiment_to_out(experiment, variant_rows)


# ── GET /execution/experiments/{experiment_id} ────────────────────────────────

@router.get(
    "/experiments/{experiment_id}",
    response_model=ExperimentOut,
    summary="Get experiment status and variant configurations",
)
async def get_experiment(experiment_id: str, db: AsyncSession = Depends(get_db)):
    exp_r = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
    exp   = exp_r.scalar_one_or_none()
    if not exp:
        raise HTTPException(status_code=404, detail="Experiment not found")

    var_r    = await db.execute(
        select(ExperimentVariant)
        .where(ExperimentVariant.experiment_id == experiment_id)
        .order_by(ExperimentVariant.created_at)
    )
    variants = list(var_r.scalars().all())
    return _experiment_to_out(exp, variants)


# ── GET /execution/experiments/{experiment_id}/results ───────────────────────

@router.get(
    "/experiments/{experiment_id}/results",
    response_model=ExperimentResultsOut,
    summary="Get winner analysis and performance comparison for an experiment",
)
async def get_experiment_results(experiment_id: str, db: AsyncSession = Depends(get_db)):
    exp_r = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
    exp   = exp_r.scalar_one_or_none()
    if not exp:
        raise HTTPException(status_code=404, detail="Experiment not found")

    var_r    = await db.execute(
        select(ExperimentVariant)
        .where(ExperimentVariant.experiment_id == experiment_id)
        .order_by(ExperimentVariant.created_at)
    )
    variants = list(var_r.scalars().all())

    # Build VariantResult objects for live winner_selector if needed
    results = [
        winner_selector.VariantResult(
            variant_tag=v.variant_tag,
            hook_style=v.hook_style,
            viral_score=v.viral_score,
            completion_rate=v.completion_rate,
            engagement_rate=v.engagement_rate,
            views=v.views,
            config=v.config or {},
        )
        for v in variants
    ]
    has_data = any(
        r.viral_score is not None or r.completion_rate is not None
        for r in results
    )

    if has_data and len(results) >= 2:
        selection = winner_selector.select(results, exp.platform)
    else:
        selection = None

    variant_outs = [
        VariantResultOut(
            variant_tag=v.variant_tag,
            hook_style=v.hook_style,
            viral_score=v.viral_score,
            completion_rate=v.completion_rate,
            engagement_rate=v.engagement_rate,
            views=v.views,
            composite_score=v.composite_score,
            is_winner=v.is_winner,
            status=v.status,
            config=v.config or {},
        )
        for v in variants
    ]

    return ExperimentResultsOut(
        experiment_id=experiment_id,
        channel_id=exp.channel_id,
        platform=exp.platform,
        topic=exp.topic,
        status=exp.status,
        winner_tag=selection.winner_tag if selection else exp.winner_variant_tag,
        winner_score=selection.winner_score if selection else exp.winner_score,
        winner_confidence=selection.confidence if selection else exp.winner_confidence,
        explanation=selection.explanation if selection else None,
        sufficient_data=selection.sufficient_data if selection else False,
        variants=variant_outs,
        results_summary=exp.results_summary or {},
        generated_at=datetime.now(timezone.utc),
    )


# ── POST /execution/generate-variants ────────────────────────────────────────

@router.post(
    "/generate-variants",
    response_model=GenerateVariantsOut,
    summary="Generate scripts for all variants in an experiment using Groq AI",
)
async def generate_variants(body: GenerateVariantsRequest, db: AsyncSession = Depends(get_db)):
    """
    Calls the AI script engine once per variant, injecting variant-specific
    adaptive parameters (hook style, pacing, CTA timing, etc.).
    """
    exp_r = await db.execute(select(Experiment).where(Experiment.id == body.experiment_id))
    exp   = exp_r.scalar_one_or_none()
    if not exp:
        raise HTTPException(status_code=404, detail="Experiment not found")

    var_r    = await db.execute(
        select(ExperimentVariant)
        .where(ExperimentVariant.experiment_id == body.experiment_id)
        .order_by(ExperimentVariant.created_at)
    )
    variants = list(var_r.scalars().all())
    if not variants:
        raise HTTPException(status_code=422, detail="No variants found for this experiment.")

    # Build VariantConfig objects for the generator
    from app.services.execution.variant_generator import VariantConfig as VC
    vc_list = [
        VC(
            variant_tag=v.variant_tag,
            hook_style=v.hook_style,
            pacing_style=v.pacing_style,
            emotional_intensity=v.emotional_intensity,
            cta_timing_pct=v.cta_timing_pct,
            duration_target=v.duration_target,
            intro_style=v.intro_style,
            experiment_dimension=v.experiment_dimension,
            rationale=v.rationale,
        )
        for v in variants
    ]

    # Generate scripts (async Groq calls)
    exp.status = "generating"
    await db.commit()

    try:
        generated = await multi_variant_generator.generate_all(
            topic=exp.topic,
            variants=vc_list,
            language=body.language,
            style=body.style,
            duration=body.duration,
        )
    except Exception as exc:
        exp.status = "failed"
        await db.commit()
        raise HTTPException(status_code=500, detail=f"Script generation failed: {exc}")

    # Persist scripts back onto variant rows
    now = datetime.now(timezone.utc)
    gen_map = {g["variant_tag"]: g for g in generated}
    for v in variants:
        g = gen_map.get(v.variant_tag, {})
        v.generated_script  = g.get("script", "")
        v.script_generated_at = now
        v.status = "script_generated" if g.get("script") else "pending"

    exp.status = "active"
    await db.commit()

    return GenerateVariantsOut(
        experiment_id=exp.id,
        channel_id=exp.channel_id,
        platform=exp.platform,
        topic=exp.topic,
        variants_generated=sum(1 for g in generated if g.get("script")),
        variants=[
            VariantScriptOut(
                variant_tag=g["variant_tag"],
                hook_style=g["hook_style"],
                pacing_style=g["pacing_style"],
                script=g["script"],
                params_used=g["params_used"],
            )
            for g in generated
        ],
        generated_at=now,
    )


# ── POST /execution/optimization/run ─────────────────────────────────────────

@router.post(
    "/optimization/run",
    response_model=OptimizationRunOut,
    summary="Run the optimization loop — select winners, promote patterns",
)
async def run_optimization(
    channel_id: str = Query(..., description="Channel to optimize"),
    body: RunOptimizationRequest = ...,
    db: AsyncSession = Depends(get_db),
):
    """
    Analyzes eligible experiments, selects winners via weighted scoring,
    and promotes successful patterns into adaptive memory.

    Safety: requires_approval=True experiments are skipped unless force=True.
    """
    channel  = await _channel_or_404(channel_id, db)
    platform = _platform_str(channel)

    result = await optimization_loop.run(
        channel_id=channel_id,
        platform=platform,
        experiment_id=body.experiment_id,
        force=body.force,
        db=db,
    )

    skipped_reason: Optional[str] = None
    if result["experiments_analyzed"] == 0:
        skipped_reason = "No eligible experiments found."

    return OptimizationRunOut(
        channel_id=channel_id,
        platform=platform,
        cycle_id=result["cycle_id"],
        experiments_analyzed=result["experiments_analyzed"],
        patterns_promoted=result["patterns_promoted"],
        improvement_score=result["improvement_score"],
        promoted_patterns=result["promoted_patterns"],
        skipped_reason=skipped_reason,
        message=result["message"],
        generated_at=datetime.now(timezone.utc),
    )


# ── GET /execution/promoted-patterns ─────────────────────────────────────────

@router.get(
    "/promoted-patterns",
    response_model=PromotedPatternsOut,
    summary="List promoted patterns for a channel",
)
async def get_promoted_patterns(
    channel_id: str = Query(..., description="Channel ID"),
    active_only: bool = Query(True, description="Only return active patterns"),
    db: AsyncSession = Depends(get_db),
):
    await _channel_or_404(channel_id, db)

    q = select(PromotedPattern).where(PromotedPattern.channel_id == channel_id)
    if active_only:
        q = q.where(PromotedPattern.is_active.is_(True))
    q = q.order_by(desc(PromotedPattern.promotion_score))

    r        = await db.execute(q)
    patterns = list(r.scalars().all())

    # Platform from first pattern or fallback
    platform = patterns[0].platform if patterns else "unknown"

    return PromotedPatternsOut(
        channel_id=channel_id,
        platform=platform,
        total=len(patterns),
        patterns=[
            PromotedPatternOut(
                id=p.id,
                pattern_type=p.pattern_type,
                pattern_value=p.pattern_value,
                confidence=p.confidence,
                promotion_score=p.promotion_score,
                times_promoted=p.times_promoted,
                is_active=p.is_active,
                source_experiment_id=p.source_experiment_id,
                promoted_at=p.promoted_at,
                last_reinforced_at=p.last_reinforced_at,
            )
            for p in patterns
        ],
    )


# ── PATCH /execution/experiments/{experiment_id}/approve ─────────────────────

@router.patch(
    "/experiments/{experiment_id}/approve",
    response_model=ExperimentOut,
    summary="Approve an experiment so optimization can promote its results",
)
async def approve_experiment(
    experiment_id: str,
    body: ApproveExperimentRequest = ...,
    db: AsyncSession = Depends(get_db),
):
    """Human approval gate — mark experiment as approved before patterns are promoted."""
    exp_r = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
    exp   = exp_r.scalar_one_or_none()
    if not exp:
        raise HTTPException(status_code=404, detail="Experiment not found")

    exp.approved = body.approved
    await db.commit()

    var_r    = await db.execute(
        select(ExperimentVariant)
        .where(ExperimentVariant.experiment_id == experiment_id)
        .order_by(ExperimentVariant.created_at)
    )
    variants = list(var_r.scalars().all())

    logger.info("[Execution] experiment=%s approved=%s", experiment_id, body.approved)
    return _experiment_to_out(exp, variants)
