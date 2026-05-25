import uuid
from sqlalchemy import Column, String, DateTime, Integer, Text, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class SocialVideo(Base):
    __tablename__ = "social_videos"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False, index=True)
    platform_video_id = Column(String(255), nullable=False)

    title = Column(String(500))
    description = Column(Text)
    thumbnail_url = Column(Text)
    published_at = Column(DateTime(timezone=True))
    duration_seconds = Column(Integer)

    last_synced_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    channel = relationship("SocialChannel", back_populates="videos", lazy="select")
    analytics = relationship(
        "VideoAnalytics",
        back_populates="video",
        cascade="all, delete-orphan",
        lazy="select",
    )
