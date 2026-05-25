import uuid
from sqlalchemy import Column, String, DateTime, Integer, Float, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class VideoAnalytics(Base):
    __tablename__ = "video_analytics"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_id = Column(String(36), ForeignKey("social_videos.id", ondelete="CASCADE"), nullable=False, index=True)
    collected_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Core engagement
    views = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    comments = Column(Integer, default=0)
    shares = Column(Integer, default=0)

    # Watch time
    watch_time_hours = Column(Float, default=0.0)
    average_view_duration = Column(Float, default=0.0)   # seconds
    average_view_percentage = Column(Float, default=0.0) # 0-100

    # CTR (YouTube Analytics / TikTok Research API)
    impressions = Column(Integer, default=0)
    click_through_rate = Column(Float, default=0.0)      # 0.0-1.0

    # Retention curve: list of {"position": 0.0-1.0, "retention": 0-100}
    retention_curve = Column(JSON)

    video = relationship("SocialVideo", back_populates="analytics", lazy="select")
