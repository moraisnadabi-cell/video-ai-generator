"""DB models for the Agent Negotiation Layer — Phase 16."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, JSON, DateTime, Text
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class NegotiationRecord(Base):
    __tablename__ = "economy_negotiation_records"
    id             = Column(Integer, primary_key=True, autoincrement=True)
    negotiation_id = Column(String(64), unique=True, index=True)
    initiator      = Column(String(128), index=True)
    parties        = Column(JSON)
    resource_type  = Column(String(64))
    requested_qty  = Column(Float)
    agreed_qty     = Column(Float, nullable=True)
    agreed_price   = Column(Float, nullable=True)
    outcome        = Column(String(32))   # success / failed / timeout / cancelled
    rounds         = Column(Integer)
    duration_ms    = Column(Float)
    protocol       = Column(String(64))
    conflict_flags = Column(JSON)
    metadata_      = Column("metadata", JSON)
    created_at     = Column(DateTime(timezone=True), default=_now, index=True)
