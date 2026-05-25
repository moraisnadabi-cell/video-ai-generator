"""
Recommendation storage models.

creator_recommendations  — individual recommendation records
recommendation_sessions  — one record per generation run (audit history)
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class RecommendationSession(Base):
    """One record per recommendation generation run for a channel."""
    __tablename__ = "recommendation_sessions"

    id               = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id       = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    platform         = Column(String(20), nullable=False)
    generated_at     = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    recommendation_count = Column(Integer, nullable=False, default=0)
    context_summary  = Column(JSON, nullable=False, default=dict)  # signal summary used for generation

    channel          = relationship("SocialChannel", lazy="select")
    recommendations  = relationship("CreatorRecommendation", back_populates="session",
                                    cascade="all, delete-orphan", lazy="select")

    __table_args__ = (
        Index("ix_recsession_channel_ts", "channel_id", "generated_at"),
    )


class CreatorRecommendation(Base):
    """Single actionable recommendation for a channel or video."""
    __tablename__ = "creator_recommendations"

    id                  = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id          = Column(String(36), ForeignKey("recommendation_sessions.id", ondelete="CASCADE"), nullable=False)
    channel_id          = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    video_id            = Column(String(36), ForeignKey("social_videos.id",   ondelete="SET NULL"), nullable=True)
    platform            = Column(String(20),  nullable=False)

    recommendation_type = Column(String(50),  nullable=False)   # hook|cta|duration|engagement|retention|posting|pacing
    title               = Column(String(255), nullable=False)
    description         = Column(Text,        nullable=False)
    priority            = Column(String(20),  nullable=False)   # critical|high|medium|low
    confidence          = Column(Float,       nullable=False)   # 0–1
    supporting_metrics  = Column(JSON,        nullable=False, default=dict)
    generated_at        = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    is_active           = Column(Boolean,     nullable=False, default=True)

    session  = relationship("RecommendationSession", back_populates="recommendations")
    channel  = relationship("SocialChannel", lazy="select")

    __table_args__ = (
        Index("ix_rec_channel_ts",   "channel_id", "generated_at"),
        Index("ix_rec_channel_type", "channel_id", "recommendation_type"),
        Index("ix_rec_video",        "video_id"),
        Index("ix_rec_priority",     "priority"),
    )
