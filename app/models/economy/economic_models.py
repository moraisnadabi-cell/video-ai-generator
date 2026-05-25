"""DB models for Phase 16 — Cognitive Economy Layer."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, JSON, DateTime, Text
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class ResourceTransaction(Base):
    __tablename__ = "economy_resource_transactions"
    id            = Column(Integer, primary_key=True, autoincrement=True)
    txn_id        = Column(String(64), unique=True, index=True)
    from_agent    = Column(String(128), index=True)
    to_agent      = Column(String(128), index=True)
    resource_type = Column(String(64), index=True)
    quantity      = Column(Float)
    price         = Column(Float)
    market_price  = Column(Float)
    txn_type      = Column(String(32))   # trade / allocation / transfer
    status        = Column(String(32))   # completed / failed / pending
    metadata_     = Column("metadata", JSON)
    created_at    = Column(DateTime(timezone=True), default=_now, index=True)


class BudgetSnapshot(Base):
    __tablename__ = "economy_budget_snapshots"
    id           = Column(Integer, primary_key=True, autoincrement=True)
    snapshot_id  = Column(String(64), unique=True, index=True)
    agent_id     = Column(String(128), index=True)
    budget_type  = Column(String(64))
    allocated    = Column(Float)
    spent        = Column(Float)
    remaining    = Column(Float)
    utilization  = Column(Float)
    efficiency   = Column(Float)
    metadata_    = Column("metadata", JSON)
    created_at   = Column(DateTime(timezone=True), default=_now, index=True)


class EconomicScoreRecord(Base):
    __tablename__ = "economy_score_records"
    id          = Column(Integer, primary_key=True, autoincrement=True)
    record_id   = Column(String(64), unique=True, index=True)
    agent_id    = Column(String(128), index=True)
    score_type  = Column(String(64))
    score       = Column(Float)
    factors     = Column(JSON)
    explanation = Column(Text)
    created_at  = Column(DateTime(timezone=True), default=_now, index=True)
