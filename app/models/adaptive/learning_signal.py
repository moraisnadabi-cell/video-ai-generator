"""
LearningSignal — a single performance observation feeding the adaptive engine.

Signals accumulate over time and are periodically aggregated into the
AdaptiveChannelProfile via the /refresh-learning endpoint.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, String, JSON
from sqlalchemy.orm import relationship

from app.database import Base


class LearningSignal(Base):
    __tablename__ = "learning_signals"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    video_id    = Column(String(36), ForeignKey("social_videos.id",   ondelete="SET NULL"), nullable=True)
    platform    = Column(String(20), nullable=False)

    # Signal taxonomy
    # hook_performance | retention_quality | engagement | cta_performance |
    # duration_fit | pacing_quality | viral_score
    signal_type  = Column(String(50), nullable=False)

    # Primary numeric signal value (normalised 0–1 where possible)
    signal_value = Column(Float, nullable=False)

    # Supporting context: hook_type used, duration, cta_timing, style, etc.
    context     = Column(JSON, nullable=False, default=dict)

    recorded_at = Column(DateTime(timezone=True), nullable=False,
                         default=lambda: datetime.now(timezone.utc))

    channel = relationship("SocialChannel", lazy="select")

    __table_args__ = (
        Index("ix_signal_channel_ts",   "channel_id", "recorded_at"),
        Index("ix_signal_channel_type", "channel_id", "signal_type"),
        Index("ix_signal_video",        "video_id"),
    )
