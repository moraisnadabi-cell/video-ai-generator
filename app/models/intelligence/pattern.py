"""
ViralPattern — a single detected pattern on a video.
Multiple patterns per video per analysis cycle.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import relationship

from app.database import Base


class ViralPattern(Base):
    __tablename__ = "viral_patterns"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_id    = Column(String(36), ForeignKey("social_videos.id",   ondelete="CASCADE"), nullable=False)
    channel_id  = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    platform    = Column(String(20), nullable=False)
    detected_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    # Pattern taxonomy
    pattern_type  = Column(String(60),  nullable=False)   # retention_drop | strong_hook | late_cta_exit | …
    pattern_label = Column(String(255), nullable=False)   # Human-readable description
    severity      = Column(String(20),  nullable=False, default="info")  # info | warning | critical | positive
    confidence    = Column(Float,       nullable=False)   # 0–1

    # Optional position in video
    timestamp_second = Column(Integer, nullable=True)

    # Supporting numbers that explain the pattern
    metrics = Column(JSON, nullable=False, default=dict)

    video   = relationship("SocialVideo",   lazy="select")
    channel = relationship("SocialChannel", lazy="select")

    __table_args__ = (
        Index("ix_pattern_video_ts",   "video_id",   "detected_at"),
        Index("ix_pattern_channel_ts", "channel_id", "detected_at"),
        Index("ix_pattern_type",       "pattern_type"),
    )
