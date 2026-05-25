"""
RetentionSnapshot — audience retention curve at each second of a video.
One set of rows per collection cycle per video (grouped by collected_at).
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


class RetentionSnapshot(Base):
    __tablename__ = "retention_snapshots"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    video_id     = Column(String(36), ForeignKey("social_videos.id", ondelete="CASCADE"), nullable=False)
    collected_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # Position in the video (0-based second; for ratio-based sources multiply by duration)
    timestamp_second     = Column(Integer, nullable=False)
    retention_percentage = Column(Float,   nullable=False)  # 0–100 %

    video = relationship("SocialVideo", lazy="select")

    __table_args__ = (
        Index("ix_retention_video_ts", "video_id", "collected_at"),
        Index("ix_retention_ts",       "timestamp_second"),
    )
