"""
ViralScore — computed viral intelligence record for a video.
Stored per-analysis so historical scores can be tracked over time.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, JSON, String
from sqlalchemy.orm import relationship

from app.database import Base


class ViralScore(Base):
    __tablename__ = "viral_scores"

    id           = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_id     = Column(String(36), ForeignKey("social_videos.id",        ondelete="CASCADE"),  nullable=False)
    snapshot_id  = Column(String(36), ForeignKey("analytics_snapshots.id",  ondelete="SET NULL"), nullable=True)
    channel_id   = Column(String(36), ForeignKey("social_channels.id",      ondelete="CASCADE"),  nullable=False)
    platform     = Column(String(20), nullable=False)
    computed_at  = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    viral_score    = Column(Float, nullable=False)   # 0–100
    confidence     = Column(Float, nullable=False)   # 0–1
    classification = Column(String(20), nullable=False)  # viral | strong | average | weak

    # Factor breakdown — {name, score, max_score, label, reason}
    factors          = Column(JSON, nullable=False, default=list)
    strongest_factors = Column(JSON, nullable=False, default=list)   # list of factor names
    weakest_factors   = Column(JSON, nullable=False, default=list)

    video   = relationship("SocialVideo",       lazy="select")
    channel = relationship("SocialChannel",     lazy="select")

    __table_args__ = (
        Index("ix_vscore_video_ts",   "video_id",   "computed_at"),
        Index("ix_vscore_channel_ts", "channel_id", "computed_at"),
    )
