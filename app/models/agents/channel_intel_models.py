"""
Channel Intelligence Agent — DB models.
Stores learned patterns, AI insights and content recommendations per channel.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text
from sqlalchemy.dialects.sqlite import JSON

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class ChannelInsightRecord(Base):
    """Full AI-generated analysis cycle for a channel (Portuguese text + structured data)."""
    __tablename__ = "channel_insights"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), nullable=False, index=True)
    platform    = Column(String(20), nullable=False)
    channel_name = Column(String(255))

    # Text from Groq (Portuguese)
    summary      = Column(Text)          # short 2-line summary
    full_analysis = Column(Text)         # full multi-paragraph analysis
    strengths    = Column(JSON)          # list[str]
    weaknesses   = Column(JSON)          # list[str]
    opportunities = Column(JSON)         # list[str]

    # Metrics snapshot used for analysis
    videos_analyzed = Column(Integer, default=0)
    avg_views       = Column(Float, default=0)
    avg_engagement  = Column(Float, default=0)
    avg_completion  = Column(Float, default=0)
    top_video_title = Column(String(500))
    top_video_views = Column(Integer, default=0)

    source       = Column(String(20), default="fallback")  # "groq" | "fallback"
    generated_at = Column(DateTime(timezone=True), default=_now, nullable=False)


class ChannelPatternRecord(Base):
    """Learned channel patterns — what's working for this creator."""
    __tablename__ = "channel_patterns"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), nullable=False, index=True)
    platform    = Column(String(20), nullable=False)

    # What works
    best_topics      = Column(JSON)   # list[{topic, avg_views, count}]
    best_durations   = Column(JSON)   # list[{range_label, avg_views}] e.g. "15-30s"
    best_hook_style  = Column(String(100))  # inferred from top video titles
    best_posting_hour = Column(Integer)     # 0-23 UTC (if available)
    best_ctr_topics  = Column(JSON)         # list[str]

    # Aggregate stats
    avg_views_top10       = Column(Float, default=0)
    avg_views_bottom10    = Column(Float, default=0)
    performance_ratio     = Column(Float, default=1.0)  # top10/bottom10
    views_trend           = Column(String(20))  # "growing" | "stable" | "declining"
    engagement_trend      = Column(String(20))

    learned_at = Column(DateTime(timezone=True), default=_now, nullable=False)


class ContentRecommendationRecord(Base):
    """AI-generated next-video recommendation for a channel."""
    __tablename__ = "content_recommendations"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id = Column(String(36), nullable=False, index=True)
    platform   = Column(String(20), nullable=False)

    topic            = Column(String(500), nullable=False)
    hook_style       = Column(String(100))
    suggested_duration = Column(Integer)  # seconds
    posting_hour     = Column(Integer)    # 0-23
    format_type      = Column(String(50)) # "tutorial" | "challenge" | "trend" | etc.
    reasoning        = Column(Text)       # Portuguese explanation
    predicted_views  = Column(Integer, default=0)
    confidence       = Column(Float, default=0.5)

    used       = Column(Boolean, default=False)
    source     = Column(String(20), default="fallback")
    created_at = Column(DateTime(timezone=True), default=_now, nullable=False)
