"""
OptimizationCycle and PromotedPattern DB models.

OptimizationCycle — audit record for each optimization run
PromotedPattern   — a successful strategy pattern that has been promoted to adaptive memory
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class OptimizationCycle(Base):
    __tablename__ = "optimization_cycles"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    platform   = Column(String(20), nullable=False)

    # experiment_promotion | scheduled_refresh | manual_trigger
    cycle_type = Column(String(50), nullable=False, default="experiment_promotion")

    experiments_analyzed = Column(Integer, nullable=False, default=0)
    patterns_promoted    = Column(Integer, nullable=False, default=0)
    improvement_score    = Column(Float,   nullable=False, default=0.0)

    # running | completed | failed
    status = Column(String(20), nullable=False, default="running")

    payload      = Column(JSON, nullable=False, default=dict)   # full cycle details
    started_at   = Column(DateTime(timezone=True), nullable=False,
                          default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime(timezone=True), nullable=True)

    channel = relationship("SocialChannel", lazy="select")

    __table_args__ = (
        Index("ix_optcycle_channel_ts", "channel_id", "started_at"),
        Index("ix_optcycle_status",     "status"),
    )


class PromotedPattern(Base):
    __tablename__ = "promoted_patterns"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    platform   = Column(String(20), nullable=False)

    # hook_style | pacing | cta_timing | emotional_intensity | duration
    pattern_type  = Column(String(50),  nullable=False)
    pattern_value = Column(String(100), nullable=False)   # e.g. "curiosity", "fast", "0.75"

    confidence       = Column(Float,   nullable=False, default=0.0)
    promotion_score  = Column(Float,   nullable=False, default=0.0)
    times_promoted   = Column(Integer, nullable=False, default=1)

    source_experiment_id = Column(String(36),
                                  ForeignKey("experiments.id", ondelete="SET NULL"),
                                  nullable=True)

    is_active = Column(Boolean, nullable=False, default=True)

    evidence = Column(JSON, nullable=False, default=dict)

    promoted_at        = Column(DateTime(timezone=True), nullable=False,
                                default=lambda: datetime.now(timezone.utc))
    last_reinforced_at = Column(DateTime(timezone=True), nullable=True)

    channel = relationship("SocialChannel", lazy="select")

    __table_args__ = (
        Index("ix_prompat_channel_type",   "channel_id", "pattern_type"),
        Index("ix_prompat_channel_active", "channel_id", "is_active"),
    )
