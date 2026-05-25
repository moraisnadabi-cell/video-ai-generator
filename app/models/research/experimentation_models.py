"""DB models for Phase 17 — Experimentation layer."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, JSON, DateTime, Text
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class ExperimentCampaignRecord(Base):
    __tablename__ = "research_experiment_campaigns"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id     = Column(String(64), unique=True, index=True)
    hypothesis_id   = Column(String(64), index=True)
    name            = Column(String(256))
    strategy        = Column(String(64))    # sequential/parallel/adaptive
    status          = Column(String(32), index=True)
    experiments_run = Column(Integer, default=0)
    success_count   = Column(Integer, default=0)
    failure_count   = Column(Integer, default=0)
    priority        = Column(Float)
    findings        = Column(JSON)
    metadata_       = Column("metadata", JSON)
    created_at      = Column(DateTime(timezone=True), default=_now, index=True)
    completed_at    = Column(DateTime(timezone=True), nullable=True)


class ExperimentRecord(Base):
    __tablename__ = "research_experiments"
    id            = Column(Integer, primary_key=True, autoincrement=True)
    experiment_id = Column(String(64), unique=True, index=True)
    campaign_id   = Column(String(64), index=True)
    hypothesis_id = Column(String(64), index=True)
    name          = Column(String(256))
    variables     = Column(JSON)
    conditions    = Column(JSON)
    outcome       = Column(String(32))    # success/failure/inconclusive/rollback
    result_data   = Column(JSON)
    confidence    = Column(Float)
    duration_ms   = Column(Float)
    worker_id     = Column(String(64))
    rollback_state = Column(JSON)
    metadata_     = Column("metadata", JSON)
    created_at    = Column(DateTime(timezone=True), default=_now, index=True)
