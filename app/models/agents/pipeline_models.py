"""
Autonomous Pipeline — DB models for pipeline runs and configuration.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text
from sqlalchemy.dialects.sqlite import JSON

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class PipelineConfig(Base):
    """Per-channel pipeline configuration."""
    __tablename__ = "pipeline_configs"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id = Column(String(36), nullable=False, unique=True, index=True)
    user_id    = Column(String(255), nullable=False)

    # Generation settings
    style          = Column(String(50), default="viral")
    duration       = Column(Integer, default=30)
    language       = Column(String(10), default="pt-BR")
    voice          = Column(String(20), default="masculina")
    voice_mode     = Column(String(10), default="api")
    caption_style  = Column(String(20), default="capcut")
    background     = Column(String(20), default="gradient")

    # Publishing
    privacy_status = Column(String(20), default="unlisted")
    auto_publish   = Column(Boolean, default=False)  # if False, creates video but waits for approval
    min_urgency    = Column(String(10), default="high")  # min alert urgency to trigger

    # Automation
    enabled        = Column(Boolean, default=False)

    updated_at = Column(DateTime(timezone=True), default=_now)


class PipelineRun(Base):
    """Record of one autonomous pipeline execution."""
    __tablename__ = "pipeline_runs"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id = Column(String(36), nullable=False, index=True)
    user_id    = Column(String(255), nullable=False)

    # Input
    trigger_topic   = Column(String(500))      # from trend alert
    trigger_urgency = Column(String(20))
    trend_alert_id  = Column(String(36))

    # Steps
    status          = Column(String(20), default="running")  # running|completed|failed|waiting_approval
    current_step    = Column(String(50))
    steps_log       = Column(JSON)    # list of {step, status, message, ts}
    error_message   = Column(Text)

    # Outputs
    script          = Column(Text)
    video_filename  = Column(String(255))
    youtube_video_id = Column(String(50))
    youtube_url     = Column(Text)

    started_at  = Column(DateTime(timezone=True), default=_now)
    finished_at = Column(DateTime(timezone=True))
