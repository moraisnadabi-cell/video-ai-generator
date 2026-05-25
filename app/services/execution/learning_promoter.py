"""
Learning Promoter.

Promotes winning experiment patterns into adaptive memory (PromotedPattern table
and LearningSignal records).  Applies diversity preservation and confidence gates
to avoid overfitting.

Has DB access.
"""
from __future__ import annotations
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.execution.optimization import PromotedPattern
from app.services.execution.winner_selector import WinnerSelection

logger = logging.getLogger(__name__)

# Safety constants
_MIN_CONFIDENCE         = 0.65   # won't promote below this
_MAX_PROMOTIONS_30D     = 5      # same pattern_type promoted at most N times in 30 days
_PROMOTION_SCORE_CAP    = 1.0
_PROMOTION_SCORE_STEP   = 0.15   # score increase per reinforcement


async def _recent_promotions_count(
    channel_id: str,
    pattern_type: str,
    db: AsyncSession,
    days: int = 30,
) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    r = await db.execute(
        select(func.count())
        .select_from(PromotedPattern)
        .where(
            PromotedPattern.channel_id == channel_id,
            PromotedPattern.pattern_type == pattern_type,
            PromotedPattern.promoted_at >= cutoff,
        )
    )
    return r.scalar() or 0


async def _upsert_pattern(
    channel_id: str,
    platform: str,
    pattern_type: str,
    pattern_value: str,
    confidence: float,
    promotion_score: float,
    source_experiment_id: Optional[str],
    evidence: Dict[str, Any],
    db: AsyncSession,
) -> PromotedPattern:
    """Update existing active pattern or create a new one."""
    r = await db.execute(
        select(PromotedPattern)
        .where(
            PromotedPattern.channel_id == channel_id,
            PromotedPattern.pattern_type == pattern_type,
            PromotedPattern.pattern_value == pattern_value,
            PromotedPattern.is_active.is_(True),
        )
        .limit(1)
    )
    existing = r.scalar_one_or_none()

    if existing:
        existing.times_promoted       += 1
        existing.confidence            = max(existing.confidence, confidence)
        existing.promotion_score       = min(
            _PROMOTION_SCORE_CAP,
            existing.promotion_score + _PROMOTION_SCORE_STEP,
        )
        existing.last_reinforced_at    = datetime.now(timezone.utc)
        existing.evidence              = evidence
        return existing

    pattern = PromotedPattern(
        channel_id=channel_id,
        platform=platform,
        pattern_type=pattern_type,
        pattern_value=str(pattern_value),
        confidence=confidence,
        promotion_score=min(_PROMOTION_SCORE_CAP, promotion_score),
        source_experiment_id=source_experiment_id,
        evidence=evidence,
    )
    db.add(pattern)
    return pattern


async def promote(
    channel_id: str,
    platform: str,
    winner: WinnerSelection,
    winning_variant_config: Dict[str, Any],
    source_experiment_id: Optional[str],
    db: AsyncSession,
    confidence_threshold: float = _MIN_CONFIDENCE,
) -> int:
    """
    Promote winning patterns from an experiment into PromotedPattern table
    and feed LearningSignal records into the adaptive memory.

    Returns the number of patterns promoted.
    """
    if not winner.sufficient_data:
        logger.info(
            "[LearningPromoter] channel=%s — insufficient data, skipping promotion",
            channel_id,
        )
        return 0

    if winner.confidence < confidence_threshold:
        logger.info(
            "[LearningPromoter] channel=%s — confidence %.2f < threshold %.2f, skipping",
            channel_id, winner.confidence, confidence_threshold,
        )
        return 0

    promoted_count = 0
    base_score = winner.winner_score / 100   # 0–1

    # Candidate patterns from winning variant config
    candidates = []

    hook = winning_variant_config.get("hook_style")
    if hook and hook != "unknown":
        candidates.append(("hook_style", hook))

    pacing = winning_variant_config.get("pacing_style")
    if pacing:
        candidates.append(("pacing", pacing))

    cta = winning_variant_config.get("cta_timing_pct")
    if cta is not None:
        candidates.append(("cta_timing", str(round(float(cta), 2))))

    intensity = winning_variant_config.get("emotional_intensity")
    if intensity:
        candidates.append(("emotional_intensity", intensity))

    for pattern_type, pattern_value in candidates:
        # Diversity preservation: don't over-promote the same pattern_type
        recent = await _recent_promotions_count(channel_id, pattern_type, db)
        if recent >= _MAX_PROMOTIONS_30D:
            logger.info(
                "[LearningPromoter] channel=%s pattern_type=%s — diversity cap reached (%d in 30d)",
                channel_id, pattern_type, recent,
            )
            continue

        evidence = {
            "winner_tag":      winner.winner_tag,
            "winner_score":    winner.winner_score,
            "confidence":      winner.confidence,
            "explanation":     winner.explanation,
            "experiment_id":   source_experiment_id,
        }

        await _upsert_pattern(
            channel_id=channel_id,
            platform=platform,
            pattern_type=pattern_type,
            pattern_value=pattern_value,
            confidence=winner.confidence,
            promotion_score=base_score,
            source_experiment_id=source_experiment_id,
            evidence=evidence,
            db=db,
        )
        promoted_count += 1

        # Also record as LearningSignal so adaptive profile can use it
        try:
            from app.services.adaptive.performance_memory import record_signal
            signal_map = {
                "hook_style":        ("hook_performance", base_score),
                "pacing":            ("retention_quality", base_score),
                "cta_timing":        ("cta_performance", base_score),
                "emotional_intensity": ("engagement", base_score),
            }
            if pattern_type in signal_map:
                sig_type, sig_val = signal_map[pattern_type]
                await record_signal(
                    channel_id=channel_id,
                    platform=platform,
                    signal_type=sig_type,
                    signal_value=sig_val,
                    context={
                        "source": "experiment_promotion",
                        "pattern_type": pattern_type,
                        "pattern_value": pattern_value,
                        "experiment_id": source_experiment_id,
                        "hook_type": hook,
                    },
                    video_id=None,
                    db=db,
                )
        except Exception as exc:
            logger.warning("[LearningPromoter] LearningSignal write failed: %s", exc)

    await db.commit()

    logger.info(
        "[LearningPromoter] channel=%s experiment=%s promoted=%d confidence=%.2f",
        channel_id, source_experiment_id, promoted_count, winner.confidence,
    )
    return promoted_count
