"""
AnalyticsSnapshot — time-series performance record for a video or channel.
One row per collection cycle per video. Never overwritten — only appended.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Column, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


class AnalyticsSnapshot(Base):
    __tablename__ = "analytics_snapshots"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    # Context
    platform   = Column(String(20), nullable=False)
    channel_id = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    video_id   = Column(String(36), ForeignKey("social_videos.id",   ondelete="CASCADE"), nullable=True)
    collected_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # Core engagement
    views    = Column(BigInteger, default=0, nullable=False)
    likes    = Column(BigInteger, default=0, nullable=False)
    comments = Column(BigInteger, default=0, nullable=False)
    shares   = Column(BigInteger, default=0, nullable=False)

    # Watch metrics
    watch_time            = Column(Float, default=0.0)  # hours
    average_view_duration = Column(Float, default=0.0)  # seconds
    completion_rate       = Column(Float, default=0.0)  # 0–100 %

    # Discovery
    impressions = Column(BigInteger, default=0)
    ctr         = Column(Float, default=0.0)   # 0–100 %

    # Derived (computed by metrics_processor before insert)
    engagement_rate = Column(Float, default=0.0)  # 0–100 %

    # ORM relationships (lazy — never auto-joined in bulk queries)
    channel = relationship("SocialChannel", lazy="select")
    video   = relationship("SocialVideo",   lazy="select")

    __table_args__ = (
        Index("ix_snap_channel_ts",  "channel_id",  "collected_at"),
        Index("ix_snap_video_ts",    "video_id",    "collected_at"),
        Index("ix_snap_platform_ts", "platform",    "collected_at"),
    )
