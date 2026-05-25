"""DB models for Phase 17 — Causal Testing layer."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, JSON, DateTime, Text
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class CausalTestRecord(Base):
    __tablename__ = "research_causal_tests"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    test_id         = Column(String(64), unique=True, index=True)
    hypothesis_id   = Column(String(64), index=True)
    cause           = Column(String(256))
    effect          = Column(String(256))
    test_type       = Column(String(64))   # correlation/ablation/counterfactual/rct
    confidence      = Column(Float, index=True)
    p_value         = Column(Float)
    effect_size     = Column(Float)
    falsified       = Column(Boolean, default=False)
    contradictions  = Column(JSON)
    variables       = Column(JSON)
    result_data     = Column(JSON)
    created_at      = Column(DateTime(timezone=True), default=_now, index=True)


class DiscoveryRecord(Base):
    __tablename__ = "research_discoveries"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    discovery_id    = Column(String(64), unique=True, index=True)
    discovery_type  = Column(String(64), index=True)  # optimization/blindspot/novel_strategy
    domain          = Column(String(64), index=True)
    description     = Column(Text)
    impact_score    = Column(Float, index=True)
    novelty_score   = Column(Float)
    actionability   = Column(Float)
    evidence        = Column(JSON)
    recommendations = Column(JSON)
    created_at      = Column(DateTime(timezone=True), default=_now, index=True)
