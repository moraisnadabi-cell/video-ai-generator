"""
Channel Intelligence Enhanced — DB models for calendar, per-video analysis,
niche benchmarks and trend alerts.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text
from sqlalchemy.dialects.sqlite import JSON

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class ContentCalendarEntry(Base):
    """One slot in the 30-day content calendar."""
    __tablename__ = "content_calendar"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), nullable=False, index=True)
    platform    = Column(String(20), nullable=False)

    publish_date   = Column(String(10), nullable=False)   # YYYY-MM-DD
    publish_hour   = Column(Integer, default=18)           # 0-23
    topic          = Column(String(500), nullable=False)
    hook_suggestion = Column(Text)
    format_type    = Column(String(50))                   # tutorial|challenge|trend|etc
    estimated_views = Column(Integer, default=0)
    rationale      = Column(Text)                         # why this day/topic
    status         = Column(String(20), default="pending") # pending|published|skipped
    generated_at   = Column(DateTime(timezone=True), default=_now)


class VideoPerformanceAnalysis(Base):
    """AI analysis for a specific published video."""
    __tablename__ = "video_performance_analyses"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), nullable=False, index=True)
    video_id    = Column(String(36), nullable=False, index=True)
    platform    = Column(String(20), nullable=False)

    video_title   = Column(String(500))
    viral_score   = Column(Float, default=0)              # 0-100
    grade         = Column(String(2))                      # A+, A, B, C, D, F
    summary       = Column(Text)                           # 1-line PT-BR
    full_analysis = Column(Text)                           # PT-BR analysis
    strengths     = Column(JSON)                           # list[str]
    weaknesses    = Column(JSON)
    suggestions   = Column(JSON)                           # list[str]

    # Metrics at time of analysis
    views         = Column(Integer, default=0)
    engagement_rate = Column(Float, default=0)
    completion_rate = Column(Float, default=0)
    ctr           = Column(Float, default=0)

    # vs channel average
    vs_avg_views      = Column(Float, default=0)   # ratio: 1.0 = average
    vs_avg_engagement = Column(Float, default=0)

    source       = Column(String(20), default="fallback")
    analyzed_at  = Column(DateTime(timezone=True), default=_now)


class NicheBenchmarkRecord(Base):
    """Niche benchmark comparison for the channel."""
    __tablename__ = "niche_benchmarks"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), nullable=False, index=True)
    platform    = Column(String(20), nullable=False)
    niche       = Column(String(200))

    # Benchmark values (from World Model creator ecosystem)
    bench_avg_views       = Column(Integer, default=0)
    bench_engagement_rate = Column(Float, default=0)
    bench_completion_rate = Column(Float, default=0)
    bench_ctr             = Column(Float, default=0)
    bench_posting_freq    = Column(Float, default=0)   # videos/week
    saturation_score      = Column(Float, default=0)   # 0-1
    opportunity_score     = Column(Float, default=0)   # 0-1

    # Channel vs benchmark
    channel_avg_views       = Column(Integer, default=0)
    channel_engagement_rate = Column(Float, default=0)
    channel_completion_rate = Column(Float, default=0)
    channel_ctr             = Column(Float, default=0)

    summary       = Column(Text)
    source        = Column(String(20), default="fallback")
    fetched_at    = Column(DateTime(timezone=True), default=_now)


class TrendAlertRecord(Base):
    """Trending topic alert for the channel's niche."""
    __tablename__ = "trend_alerts"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), nullable=False, index=True)
    platform    = Column(String(20), nullable=False)

    topic          = Column(String(500), nullable=False)
    urgency        = Column(String(20), default="medium")  # high|medium|low
    window_days    = Column(Integer, default=7)             # days before peak
    trend_strength = Column(Float, default=0)               # 0-1
    opportunity_score = Column(Float, default=0)            # 0-1
    suggested_hook = Column(Text)
    reasoning      = Column(Text)
    is_read        = Column(Boolean, default=False)
    detected_at    = Column(DateTime(timezone=True), default=_now)
