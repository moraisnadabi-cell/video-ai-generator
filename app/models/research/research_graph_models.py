"""DB models for Phase 17 — Research Graph layer."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, JSON, DateTime, Text
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class ResearchNodeRecord(Base):
    __tablename__ = "research_graph_nodes"
    id          = Column(Integer, primary_key=True, autoincrement=True)
    node_id     = Column(String(64), unique=True, index=True)
    graph_id    = Column(String(64), index=True)
    node_type   = Column(String(32), index=True)  # hypothesis/experiment/discovery/finding
    label       = Column(String(256))
    domain      = Column(String(64), index=True)
    score       = Column(Float)
    depth       = Column(Integer, default=0)
    payload     = Column(JSON)
    created_at  = Column(DateTime(timezone=True), default=_now, index=True)


class ResearchEdgeRecord(Base):
    __tablename__ = "research_graph_edges"
    id            = Column(Integer, primary_key=True, autoincrement=True)
    edge_id       = Column(String(64), unique=True, index=True)
    graph_id      = Column(String(64), index=True)
    source_id     = Column(String(64), index=True)
    target_id     = Column(String(64), index=True)
    edge_type     = Column(String(32))   # causal/dependency/contradiction/supports
    weight        = Column(Float, default=1.0)
    confidence    = Column(Float, default=0.5)
    created_at    = Column(DateTime(timezone=True), default=_now, index=True)
