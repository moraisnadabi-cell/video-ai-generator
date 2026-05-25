"""
Experiment and ExperimentVariant DB models.

Experiment   — one A/B test (control + N variants on a topic/dimension)
ExperimentVariant — one configuration variant within an experiment
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class Experiment(Base):
    __tablename__ = "experiments"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    platform    = Column(String(20), nullable=False)

    topic            = Column(String(255), nullable=False)
    hypothesis       = Column(Text,        nullable=False, default="")
    experiment_type  = Column(String(50),  nullable=False, default="hook_style")
    # hook_style | pacing | cta_timing | multi_dimension

    n_variants       = Column(Integer, nullable=False, default=2)

    # created | generating | active | analyzing | completed | failed
    status           = Column(String(30), nullable=False, default="created")

    # Safety: human must approve before optimization promotes this experiment
    requires_approval = Column(Boolean, nullable=False, default=True)
    approved          = Column(Boolean, nullable=False, default=False)

    winner_variant_tag = Column(String(30), nullable=True)   # "control" | "variant_a" etc.
    winner_score       = Column(Float,      nullable=True)
    winner_confidence  = Column(Float,      nullable=True)

    config          = Column(JSON, nullable=False, default=dict)   # experiment-level config
    results_summary = Column(JSON, nullable=False, default=dict)   # populated after optimization

    created_at    = Column(DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc))
    activated_at  = Column(DateTime(timezone=True), nullable=True)
    completed_at  = Column(DateTime(timezone=True), nullable=True)

    channel  = relationship("SocialChannel", lazy="select")
    variants = relationship("ExperimentVariant", back_populates="experiment",
                            cascade="all, delete-orphan", lazy="select")

    __table_args__ = (
        Index("ix_exp_channel_status", "channel_id", "status"),
        Index("ix_exp_channel_ts",     "channel_id", "created_at"),
    )


class ExperimentVariant(Base):
    __tablename__ = "experiment_variants"

    id            = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    experiment_id = Column(String(36), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False)
    channel_id    = Column(String(36), nullable=False)   # denormalised for fast queries

    variant_tag   = Column(String(30),  nullable=False)   # "control" | "variant_a" | ...
    hook_style    = Column(String(50),  nullable=False, default="unknown")
    pacing_style  = Column(String(20),  nullable=False, default="medium")
    emotional_intensity = Column(String(20), nullable=False, default="medium")
    cta_timing_pct      = Column(Float,       nullable=False, default=0.82)
    duration_target     = Column(Integer,     nullable=False, default=30)
    intro_style         = Column(String(30),  nullable=False, default="direct")
    experiment_dimension = Column(String(50), nullable=False, default="hook_style")
    rationale            = Column(Text,       nullable=False, default="")

    # Populated when scripts are generated
    generated_script = Column(Text, nullable=True)
    script_generated_at = Column(DateTime(timezone=True), nullable=True)

    # Populated when creator publishes the variant
    video_id = Column(String(36), ForeignKey("social_videos.id", ondelete="SET NULL"),
                      nullable=True)

    # Performance results (populated by optimization loop)
    viral_score      = Column(Float,   nullable=True)
    completion_rate  = Column(Float,   nullable=True)
    engagement_rate  = Column(Float,   nullable=True)
    views            = Column(Integer, nullable=True)
    composite_score  = Column(Float,   nullable=True)
    is_winner        = Column(Boolean, nullable=False, default=False)

    # pending | script_generated | active | results_available | winner | loser
    status = Column(String(30), nullable=False, default="pending")

    config      = Column(JSON, nullable=False, default=dict)   # full variant config snapshot
    created_at  = Column(DateTime(timezone=True), nullable=False,
                         default=lambda: datetime.now(timezone.utc))

    experiment = relationship("Experiment", back_populates="variants")

    __table_args__ = (
        Index("ix_expvar_experiment", "experiment_id"),
        Index("ix_expvar_channel",    "channel_id"),
        Index("ix_expvar_video",      "video_id"),
    )
