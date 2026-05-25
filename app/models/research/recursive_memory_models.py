"""DB models for Phase 17 — Recursive Memory layer."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, JSON, DateTime, Text
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class MemoryArchiveRecord(Base):
    __tablename__ = "research_memory_archive"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    archive_id      = Column(String(64), unique=True, index=True)
    source_type     = Column(String(64), index=True)  # hypothesis/experiment/discovery/causal
    source_id       = Column(String(64), index=True)
    domain          = Column(String(64), index=True)
    summary         = Column(Text)
    outcome         = Column(String(32))   # success/failure/inconclusive
    confidence      = Column(Float)
    impact_score    = Column(Float)
    tags            = Column(JSON)
    payload         = Column(JSON)
    generation      = Column(Integer, default=0)
    recalled_count  = Column(Integer, default=0)
    last_recalled   = Column(DateTime(timezone=True), nullable=True)
    created_at      = Column(DateTime(timezone=True), default=_now, index=True)


class MemoryIndexRecord(Base):
    __tablename__ = "research_memory_index"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    index_id        = Column(String(64), unique=True, index=True)
    archive_id      = Column(String(64), index=True)
    keyword         = Column(String(128), index=True)
    relevance_score = Column(Float)
    created_at      = Column(DateTime(timezone=True), default=_now, index=True)


class FailureMemoryRecord(Base):
    __tablename__ = "research_failure_memory"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    failure_id      = Column(String(64), unique=True, index=True)
    source_id       = Column(String(64), index=True)
    failure_type    = Column(String(64), index=True)  # hypothesis_refuted/experiment_failed/causal_falsified
    domain          = Column(String(64), index=True)
    description     = Column(Text)
    root_cause      = Column(Text)
    lesson          = Column(Text)
    prevention_hint = Column(Text)
    severity        = Column(Float)
    payload         = Column(JSON)
    created_at      = Column(DateTime(timezone=True), default=_now, index=True)
