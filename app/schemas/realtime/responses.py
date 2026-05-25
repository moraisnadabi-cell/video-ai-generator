"""
Pydantic response schemas for Phase 8 — Real-Time Cognitive Intelligence Layer.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Event schemas ─────────────────────────────────────────────────────────────

class PublishEventRequest(BaseModel):
    channel_id: str
    platform: str
    event_type: str
    source: str
    payload: Dict[str, Any] = {}


class EventOut(BaseModel):
    id: str
    channel_id: str
    platform: str
    event_type: str
    source: str
    payload: Dict[str, Any]
    processed: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class PublishEventOut(BaseModel):
    event_id: str
    event_type: str
    channel_id: str
    queued: bool
    message: str


class EventHistoryOut(BaseModel):
    channel_id: str
    total: int
    events: List[EventOut]


# ── Drift signal schemas ──────────────────────────────────────────────────────

class DriftSignalOut(BaseModel):
    id: str
    channel_id: str
    platform: str
    drift_type: str
    magnitude: float
    confidence: float
    description: str
    window_size: int
    is_active: bool
    detected_at: datetime

    model_config = {"from_attributes": True}


class DriftSignalsOut(BaseModel):
    channel_id: str
    platform: str
    total_active: int
    signals: List[DriftSignalOut]
    overall_drift_severity: str   # none | mild | moderate | severe
    generated_at: datetime


# ── Strategic alert schemas ───────────────────────────────────────────────────

class AlertOut(BaseModel):
    id: str
    channel_id: str
    platform: str
    alert_type: str
    severity: str
    title: str
    description: str
    is_read: bool
    cooldown_until: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class AlertsOut(BaseModel):
    channel_id: str
    total_unread: int
    alerts: List[AlertOut]


class MarkReadRequest(BaseModel):
    alert_ids: List[str]


class MarkReadOut(BaseModel):
    marked_count: int
    message: str


# ── Cognitive state schemas ───────────────────────────────────────────────────

class CognitiveStateOut(BaseModel):
    id: str
    channel_id: str
    platform: str
    strategic_direction: str
    urgency_level: str
    active_priorities: List[str]
    dominant_hook: Optional[str]
    agent_agreement_score: float
    consensus_confidence: float
    drift_summary: Dict[str, Any]
    events_processed: int
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Live consensus schemas ────────────────────────────────────────────────────

class LiveConsensusOut(BaseModel):
    channel_id: str
    platform: str
    strategic_direction: str
    urgency_level: str
    consensus_confidence: float
    agent_agreement_score: float
    active_priorities: List[str]
    top_drift_signals: List[DriftSignalOut]
    unread_alerts: int
    last_state_at: Optional[datetime]
    generated_at: datetime
