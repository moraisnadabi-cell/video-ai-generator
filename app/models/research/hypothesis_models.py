"""DB models for Phase 17 — Hypothesis layer."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, JSON, DateTime, Text
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class HypothesisRecord(Base):
    __tablename__ = "research_hypotheses"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    hypothesis_id   = Column(String(64), unique=True, index=True)
    parent_id       = Column(String(64), nullable=True, index=True)
    domain          = Column(String(64), index=True)
    statement       = Column(Text)
    rationale       = Column(Text)
    confidence      = Column(Float)
    strategic_value = Column(Float)
    novelty         = Column(Float)
    testability     = Column(Float)
    rank_score      = Column(Float, index=True)
    status          = Column(String(32), index=True)  # pending/testing/confirmed/refuted/archived
    generation      = Column(Integer, default=0)       # recursion depth
    tags            = Column(JSON)
    metadata_       = Column("metadata", JSON)
    created_at      = Column(DateTime(timezone=True), default=_now, index=True)
    updated_at      = Column(DateTime(timezone=True), default=_now, onupdate=_now)


class HypothesisLineageRecord(Base):
    __tablename__ = "research_hypothesis_lineage"
    id            = Column(Integer, primary_key=True, autoincrement=True)
    lineage_id    = Column(String(64), unique=True, index=True)
    root_id       = Column(String(64), index=True)
    hypothesis_id = Column(String(64), index=True)
    ancestor_ids  = Column(JSON)
    evolution_step = Column(Integer)
    mutation_type  = Column(String(64))   # refinement/expansion/contradiction/merge
    delta_confidence = Column(Float)
    created_at    = Column(DateTime(timezone=True), default=_now, index=True)
