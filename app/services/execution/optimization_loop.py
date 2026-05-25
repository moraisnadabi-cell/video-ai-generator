"""
Optimization Loop.

Orchestrates the full optimization cycle:
  1. Find eligible experiments for a channel
  2. Collect variant performance data (from ViralScore / AnalyticsSnapshot)
  3. Run winner selection
  4. Promote winning patterns via learning_promoter
  5. Update experiment status
  6. Record OptimizationCycle

Has DB access.
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics.snapshot import AnalyticsSnapshot
from app.models.execution.experiment import Experiment, ExperimentVariant
from app.models.execution.optimization import OptimizationCycle
from app.models.intelligence.viral_score import ViralScore
from app.models.social.video import SocialVideo
from app.services.execution import experiment_runner, winner_selector, learning_promoter
from app.services.execution.winner_selector import VariantResult

logger = logging.getLogger(__name__)

_ELIGIBLE_STATUSES = {"active", "analyzing"}


async def _fetch_variant_result(
    variant: ExperimentVariant,
    db: AsyncSession,
) -> Optional[VariantResult]:
    """
    Gather performance data for a variant.
    If variant.video_id is set, read its ViralScore + AnalyticsSnapshot.
    Otherwise, look for published videos whose hook_type matches variant.hook_style.
    """
    viral_score = completion_rate = engagement_rate = None
    views = None

    if variant.video_id:
        # Direct video link
        vs_r = await db.execute(
            select(ViralScore)
            .where(ViralScore.video_id == variant.video_id)
            .order_by(desc(ViralScore.computed_at))
            .limit(1)
        )
        vs = vs_r.scalar_one_or_none()
        if vs:
            viral_score = vs.viral_score

        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == variant.video_id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()
        if snap:
            completion_rate = snap.completion_rate
            engagement_rate = snap.engagement_rate
            views           = snap.views
    else:
        # Indirect match: find videos with matching hook_type for this channel
        from app.services.intelligence.hook_analyzer import analyze as detect_hook

        vids_r = await db.execute(
            select(SocialVideo)
            .where(SocialVideo.channel_id == variant.channel_id)
            .order_by(desc(SocialVideo.published_at))
            .limit(30)
        )
        videos = list(vids_r.scalars().all())

        matched_vs:   List[float] = []
        matched_comp: List[float] = []
        matched_eng:  List[float] = []
        matched_views: List[int]  = []

        for vid in videos:
            if not vid.title:
                continue
            try:
                ha = detect_hook(title=vid.title, description=vid.description or "")
            except Exception:
                continue
            if ha.primary_hook != variant.hook_style:
                continue

            vs_r = await db.execute(
                select(ViralScore)
                .where(ViralScore.video_id == vid.id)
                .order_by(desc(ViralScore.computed_at))
                .limit(1)
            )
            vs = vs_r.scalar_one_or_none()
            if vs:
                matched_vs.append(vs.viral_score)

            snap_r = await db.execute(
                select(AnalyticsSnapshot)
                .where(AnalyticsSnapshot.video_id == vid.id)
                .order_by(desc(AnalyticsSnapshot.collected_at))
                .limit(1)
            )
            snap = snap_r.scalar_one_or_none()
            if snap:
                if snap.completion_rate:
                    matched_comp.append(snap.completion_rate)
                if snap.engagement_rate:
                    matched_eng.append(snap.engagement_rate)
                if snap.views:
                    matched_views.append(snap.views)

        def _avg(lst):
            return sum(lst) / len(lst) if lst else None

        viral_score     = _avg(matched_vs)
        completion_rate = _avg(matched_comp)
        engagement_rate = _avg(matched_eng)
        views           = int(_avg(matched_views)) if matched_views else None

    if all(v is None for v in [viral_score, completion_rate, engagement_rate]):
        return None

    return VariantResult(
        variant_tag=variant.variant_tag,
        hook_style=variant.hook_style,
        viral_score=viral_score,
        completion_rate=completion_rate,
        engagement_rate=engagement_rate,
        views=views,
        config=variant.config or {},
    )


async def _run_for_experiment(
    experiment: Experiment,
    force: bool,
    db: AsyncSession,
) -> Dict[str, Any]:
    """Process a single experiment. Returns a summary dict."""
    # Safety validation
    variants_r = await db.execute(
        select(ExperimentVariant)
        .where(ExperimentVariant.experiment_id == experiment.id)
    )
    variants = list(variants_r.scalars().all())

    exp_dict  = {"id": experiment.id, "requires_approval": experiment.requires_approval,
                 "approved": experiment.approved, "status": experiment.status}
    var_dicts = [{"viral_score": v.viral_score, "completion_rate": v.completion_rate}
                 for v in variants]
    can_promote, reason = experiment_runner.validate_for_promotion(exp_dict, var_dicts, force)

    if not can_promote:
        logger.info("[OptimizationLoop] exp=%s skip: %s", experiment.id, reason)
        return {"experiment_id": experiment.id, "status": "skipped", "reason": reason,
                "patterns_promoted": 0}

    # Collect results for each variant
    results: List[VariantResult] = []
    for v in variants:
        result = await _fetch_variant_result(v, db)
        if result:
            results.append(result)
            # Persist performance back onto the variant row
            v.viral_score      = result.viral_score
            v.completion_rate  = result.completion_rate
            v.engagement_rate  = result.engagement_rate
            v.views            = result.views

    if len(results) < 2:
        logger.info("[OptimizationLoop] exp=%s — not enough data (%d results)", experiment.id, len(results))
        return {"experiment_id": experiment.id, "status": "insufficient_data",
                "reason": "Less than 2 variants have data.", "patterns_promoted": 0}

    selection = winner_selector.select(results, experiment.platform)

    # Mark winner/loser on variant rows
    for v in variants:
        if v.variant_tag == selection.winner_tag:
            v.is_winner       = True
            v.composite_score = selection.winner_score
            v.status          = "winner"
        elif v.variant_tag in selection.loser_tags:
            v.status          = "loser"
        else:
            v.status          = "results_available"

    # Promote winning patterns
    winning_variant = next((v for v in variants if v.variant_tag == selection.winner_tag), None)
    winning_config  = winning_variant.config if winning_variant else {}
    promoted = await learning_promoter.promote(
        channel_id=experiment.channel_id,
        platform=experiment.platform,
        winner=selection,
        winning_variant_config=winning_config,
        source_experiment_id=experiment.id,
        db=db,
    )

    # Update experiment
    experiment.status              = "completed"
    experiment.winner_variant_tag  = selection.winner_tag
    experiment.winner_score        = selection.winner_score
    experiment.winner_confidence   = selection.confidence
    experiment.completed_at        = datetime.now(timezone.utc)
    experiment.results_summary     = {
        "winner_tag":      selection.winner_tag,
        "winner_score":    selection.winner_score,
        "confidence":      selection.confidence,
        "explanation":     selection.explanation,
        "sufficient_data": selection.sufficient_data,
        "scored_variants": selection.scored_variants,
    }

    await db.commit()

    return {
        "experiment_id":    experiment.id,
        "status":           "completed",
        "winner_tag":       selection.winner_tag,
        "patterns_promoted": promoted,
        "confidence":       selection.confidence,
    }


async def run(
    channel_id: str,
    platform: str,
    experiment_id: Optional[str],
    force: bool,
    db: AsyncSession,
) -> Dict[str, Any]:
    """
    Run the optimization loop for a channel.
    If experiment_id is given, process only that experiment.
    Otherwise, process all eligible experiments for the channel.
    """
    cycle = OptimizationCycle(
        channel_id=channel_id,
        platform=platform,
        cycle_type="experiment_promotion",
    )
    db.add(cycle)
    await db.flush()   # get cycle.id without committing

    try:
        if experiment_id:
            exp_r = await db.execute(
                select(Experiment).where(
                    Experiment.id == experiment_id,
                    Experiment.channel_id == channel_id,
                )
            )
            experiments = [exp_r.scalar_one_or_none()]
            experiments = [e for e in experiments if e is not None]
        else:
            exp_r = await db.execute(
                select(Experiment).where(
                    Experiment.channel_id == channel_id,
                    Experiment.status.in_(list(_ELIGIBLE_STATUSES) + ["created"]),
                )
            )
            experiments = list(exp_r.scalars().all())

        summaries: List[Dict[str, Any]] = []
        total_promoted = 0
        total_analyzed = 0

        for exp in experiments:
            summary = await _run_for_experiment(exp, force, db)
            summaries.append(summary)
            total_analyzed += 1
            if summary.get("status") == "completed":
                total_promoted += summary.get("patterns_promoted", 0)

        improvement_score = round(total_promoted / max(total_analyzed, 1) * 10, 2)
        promoted_labels   = [
            s["winner_tag"]
            for s in summaries
            if s.get("status") == "completed"
        ]

        cycle.experiments_analyzed = total_analyzed
        cycle.patterns_promoted    = total_promoted
        cycle.improvement_score    = improvement_score
        cycle.status               = "completed"
        cycle.completed_at         = datetime.now(timezone.utc)
        cycle.payload              = {"summaries": summaries}

        await db.commit()

        msg = (
            f"Optimization complete. {total_analyzed} experiment(s) analyzed, "
            f"{total_promoted} pattern(s) promoted."
        )

        logger.info(
            "[OptimizationLoop] channel=%s analyzed=%d promoted=%d cycle=%s",
            channel_id, total_analyzed, total_promoted, cycle.id,
        )

        return {
            "cycle_id":             cycle.id,
            "experiments_analyzed": total_analyzed,
            "patterns_promoted":    total_promoted,
            "improvement_score":    improvement_score,
            "promoted_patterns":    promoted_labels,
            "message":              msg,
        }

    except Exception as exc:
        cycle.status = "failed"
        cycle.payload = {"error": str(exc)}
        await db.commit()
        logger.exception("[OptimizationLoop] channel=%s failed: %s", channel_id, exc)
        raise
