"""
Agent Memory System.

AgentAnalysisRun   — one record per full multi-agent analysis
AgentObservation   — one per agent per run (observations + recommendations)
AgentConflict      — conflicts detected during consensus
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class AgentAnalysisRun(Base):
    __tablename__ = "agent_analysis_runs"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id = Column(String(36), ForeignKey("social_channels.id", ondelete="CASCADE"), nullable=False)
    platform   = Column(String(20), nullable=False)

    agents_ran             = Column(JSON,    nullable=False, default=list)   # ["hook", "retention", ...]
    total_recommendations  = Column(Integer, nullable=False, default=0)
    total_conflicts        = Column(Integer, nullable=False, default=0)
    consensus_confidence   = Column(Float,   nullable=False, default=0.0)
    strategic_direction    = Column(String(30), nullable=False, default="maintain")
    agent_agreement_score  = Column(Float,   nullable=False, default=0.0)

    consensus_summary = Column(JSON, nullable=False, default=dict)

    # running | completed | failed
    status     = Column(String(20), nullable=False, default="running")
    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime(timezone=True), nullable=True)

    channel      = relationship("SocialChannel", lazy="select")
    observations = relationship("AgentObservation", back_populates="run",
                                cascade="all, delete-orphan", lazy="select")
    conflicts    = relationship("AgentConflict", back_populates="run",
                                cascade="all, delete-orphan", lazy="select")

    __table_args__ = (
        Index("ix_agentrun_channel_ts", "channel_id", "created_at"),
        Index("ix_agentrun_status",     "status"),
    )


class AgentObservation(Base):
    __tablename__ = "agent_observations"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id     = Column(String(36), ForeignKey("agent_analysis_runs.id", ondelete="CASCADE"), nullable=False)
    channel_id = Column(String(36), nullable=False)

    agent_name  = Column(String(50), nullable=False)   # "HookAgent", "RetentionAgent", etc.
    agent_type  = Column(String(30), nullable=False)   # hook | retention | cta | strategy | trend | experiment | platform

    observations      = Column(JSON, nullable=False, default=list)   # List[str]
    recommendations   = Column(JSON, nullable=False, default=list)   # List[Dict]
    confidence        = Column(Float, nullable=False, default=0.0)
    priority          = Column(String(10), nullable=False, default="medium")

    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))

    run = relationship("AgentAnalysisRun", back_populates="observations")

    __table_args__ = (
        Index("ix_agentobs_run",        "run_id"),
        Index("ix_agentobs_channel",    "channel_id"),
        Index("ix_agentobs_agent_type", "agent_type"),
    )


class AgentConflict(Base):
    __tablename__ = "agent_conflicts"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id     = Column(String(36), ForeignKey("agent_analysis_runs.id", ondelete="CASCADE"), nullable=False)
    channel_id = Column(String(36), nullable=False)

    dimension          = Column(String(50), nullable=False)   # hook_style | pacing | cta_timing | ...
    agents_in_conflict = Column(JSON,       nullable=False, default=list)   # ["HookAgent", "TrendAgent"]
    competing_values   = Column(JSON,       nullable=False, default=dict)   # {"HookAgent": "curiosity", ...}
    resolution         = Column(String(100), nullable=False, default="")
    resolution_confidence = Column(Float, nullable=False, default=0.0)
    description        = Column(Text, nullable=False, default="")

    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))

    run = relationship("AgentAnalysisRun", back_populates="conflicts")

    __table_args__ = (
        Index("ix_agentconflict_run",     "run_id"),
        Index("ix_agentconflict_channel", "channel_id"),
    )
