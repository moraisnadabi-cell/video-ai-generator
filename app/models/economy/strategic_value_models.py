"""DB models for strategic opportunity scoring and simulation — Phase 16."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, JSON, DateTime, Text
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class StrategicOpportunityRecord(Base):
    __tablename__ = "economy_strategic_opportunities"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    opportunity_id  = Column(String(64), unique=True, index=True)
    description     = Column(Text)
    category        = Column(String(64))
    score           = Column(Float, index=True)
    risk_score      = Column(Float)
    roi_estimate    = Column(Float)
    time_horizon    = Column(String(32))
    confidence      = Column(Float)
    factors         = Column(JSON)
    recommendations = Column(JSON)
    created_at      = Column(DateTime(timezone=True), default=_now, index=True)


class SimulationRecord(Base):
    __tablename__ = "economy_simulation_records"
    id          = Column(Integer, primary_key=True, autoincrement=True)
    sim_id      = Column(String(64), unique=True, index=True)
    sim_type    = Column(String(64))
    scenario    = Column(JSON)
    result      = Column(JSON)
    duration_ms = Column(Float)
    passed      = Column(Boolean)
    notes       = Column(Text)
    created_at  = Column(DateTime(timezone=True), default=_now, index=True)
