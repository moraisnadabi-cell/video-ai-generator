"""
StrategicMemory — persistent record of strategic decisions, experiments,
audience shifts, and platform pivots for a channel.

Accumulates over time and feeds the autonomous intelligence layer.
Compatible with future ML feature extraction.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class StrategicMemory(Base):
    __tablename__ = "strategic_memories"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    platform    = Column(String(20), nullable=False)

    # Memory taxonomy
    # strategy_report | experiment_proposal | platform_decision |
    # content_plan | trend_opportunity | audience_shift | niche_discovery
    memory_type = Column(String(50), nullable=False)

    title       = Column(String(255), nullable=False)
    summary     = Column(Text,        nullable=False)

    # Outcome (filled in later when result is known)
    outcome     = Column(String(20),  nullable=False, default="unknown")  # positive|negative|neutral|unknown
    confidence  = Column(Float,       nullable=False, default=0.0)

    # Full structured payload for this memory record
    payload     = Column(JSON, nullable=False, default=dict)

    recorded_at = Column(DateTime(timezone=True), nullable=False,
                         default=lambda: datetime.now(timezone.utc))
    is_active   = Column(Boolean, nullable=False, default=True)

    channel = relationship("SocialChannel", lazy="select")

    __table_args__ = (
        Index("ix_strmem_channel_ts",   "channel_id", "recorded_at"),
        Index("ix_strmem_channel_type", "channel_id", "memory_type"),
        Index("ix_strmem_outcome",      "outcome"),
    )
