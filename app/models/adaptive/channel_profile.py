"""
AdaptiveChannelProfile — persisted adaptive learning state for a channel.

One record per channel.  Updated every time /adaptive/channels/{id}/refresh-learning
is called or a new script is generated with adaptive parameters.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import relationship

from app.database import Base


class AdaptiveChannelProfile(Base):
    __tablename__ = "adaptive_channel_profiles"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"),
                        nullable=False, unique=True)
    platform   = Column(String(20), nullable=False)

    # ── Learned script parameters ────────────────────────────────────────────
    preferred_hook_type   = Column(String(50),  nullable=False, default="unknown")
    hook_confidence       = Column(Float,       nullable=False, default=0.0)
    ideal_duration_min    = Column(Integer,     nullable=True)   # seconds
    ideal_duration_max    = Column(Integer,     nullable=True)
    cta_timing_pct        = Column(Float,       nullable=False, default=0.82)  # 0–1
    pacing_style          = Column(String(20),  nullable=False, default="medium")  # fast|medium|slow
    intro_style           = Column(String(30),  nullable=False, default="direct")  # direct|question|contextual
    emotional_intensity   = Column(String(20),  nullable=False, default="medium")  # low|medium|high

    # ── Learning metadata ─────────────────────────────────────────────────────
    scripts_generated      = Column(Integer, nullable=False, default=0)
    learning_cycles        = Column(Integer, nullable=False, default=0)
    last_refreshed_at      = Column(DateTime(timezone=True), nullable=True)
    created_at             = Column(DateTime(timezone=True), nullable=False,
                                    default=lambda: datetime.now(timezone.utc))

    # ── Aggregated signal history (JSON) ─────────────────────────────────────
    # Stores running averages and best-performing values
    performance_signals    = Column(JSON, nullable=False, default=dict)

    # ── Computed adaptive prompt modifiers ───────────────────────────────────
    script_parameters      = Column(JSON, nullable=False, default=dict)

    channel = relationship("SocialChannel", lazy="select")

    __table_args__ = (
        Index("ix_adaptive_profile_channel", "channel_id"),
    )
