"""DB models for resource allocation tracking — Phase 16."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, JSON, DateTime
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class ComputeAllocationRecord(Base):
    __tablename__ = "economy_compute_allocations"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    allocation_id   = Column(String(64), unique=True, index=True)
    agent_id        = Column(String(128), index=True)
    resource_type   = Column(String(64))
    quantity        = Column(Float)
    priority        = Column(Float)
    strategic_value = Column(Float)
    efficiency      = Column(Float)
    status          = Column(String(32))   # active / released / expired
    expires_at      = Column(DateTime(timezone=True), nullable=True)
    metadata_       = Column("metadata", JSON)
    created_at      = Column(DateTime(timezone=True), default=_now, index=True)


class ResourceRegistryRecord(Base):
    __tablename__ = "economy_resource_registry"
    id             = Column(Integer, primary_key=True, autoincrement=True)
    resource_id    = Column(String(64), unique=True, index=True)
    resource_type  = Column(String(64), index=True)
    capacity       = Column(Float)
    available      = Column(Float)
    reserved       = Column(Float)
    owner          = Column(String(128))
    tier           = Column(String(32))
    scarcity_index = Column(Float)
    metadata_      = Column("metadata", JSON)
    created_at     = Column(DateTime(timezone=True), default=_now, index=True)
    updated_at     = Column(DateTime(timezone=True), default=_now, onupdate=_now)
