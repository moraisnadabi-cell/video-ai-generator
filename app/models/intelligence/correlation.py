"""
PerformanceCorrelation — channel-level structural finding.
E.g. "Videos under 60s have 2× the completion rate on this channel."
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, JSON, String
from sqlalchemy.orm import relationship

from app.database import Base


class PerformanceCorrelation(Base):
    __tablename__ = "performance_correlations"

    id          = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id  = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    platform    = Column(String(20), nullable=False)
    computed_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    correlation_type = Column(String(60),  nullable=False)   # duration_vs_completion | duration_vs_engagement | …
    finding          = Column(String(500), nullable=False)   # Human-readable finding
    confidence       = Column(Float,       nullable=False)   # 0–1
    sample_size      = Column(Float,       nullable=False, default=0)  # number of videos analyzed

    # Statistical backing
    metrics = Column(JSON, nullable=False, default=dict)

    channel = relationship("SocialChannel", lazy="select")

    __table_args__ = (
        Index("ix_corr_channel_ts",   "channel_id",        "computed_at"),
        Index("ix_corr_channel_type", "channel_id",        "correlation_type"),
    )
