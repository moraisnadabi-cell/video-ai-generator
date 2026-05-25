"""
Live Cognitive State Engine — real-time coordination state tracker.

Maintains an in-memory snapshot of the current cognitive coordination state,
updated by events from all intelligence layers. Exposes low-latency reads
for API endpoints and the cognitive orchestrator.

Design:
  - Stateful singleton: CognitiveStateEngine (module-level instance)
  - Thread-safe: asyncio.Lock for all mutations
  - Low-latency reads: snapshot is always pre-computed
  - Safety: staleness detection — state older than TTL is flagged
  - Explainable: every state includes its source layers and update history
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_STATE_TTL_SECONDS = 300        # state older than 5 min is stale
_MAX_UPDATE_HISTORY = 50        # keep last N state updates


@dataclass
class CognitiveSnapshot:
    snapshot_id:       str
    channel_id:        Optional[str]
    platform:          Optional[str]

    # Orchestration state
    active_layers:     List[str] = field(default_factory=list)
    orchestration_mode: str = "balanced"
    recursion_depth:   int = 0

    # Routing state
    active_agents:     List[str] = field(default_factory=list)
    urgency_mode:      str = "normal"

    # Load state
    cognitive_load:    float = 0.0
    is_overloaded:     bool = False
    shed_layers:       List[str] = field(default_factory=list)

    # Attention state
    top_signal_id:     Optional[str] = None
    top_signal_type:   Optional[str] = None
    noise_ratio:       float = 0.0

    # Emergent state
    emergent_pattern_count: int = 0
    synergy_count:     int = 0
    conflict_count:    int = 0
    top_pattern_id:    Optional[str] = None

    # Meta-consensus
    directive:         str = "maintain"
    overall_urgency:   str = "low"
    meta_confidence:   float = 0.0

    # Workflow state
    workflow_is_stable: bool = True
    pending_mutations:  int = 0

    # Safety flags
    overload_detected:  bool = False
    safety_gates:       List[str] = field(default_factory=list)
    uncertainty_flag:   bool = False

    updated_at:        float = field(default_factory=time.time)
    is_stale:          bool = False
    source_layers:     List[str] = field(default_factory=list)
    explanation:       str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "snapshot_id":         self.snapshot_id,
            "channel_id":          self.channel_id,
            "platform":            self.platform,
            "active_layers":       self.active_layers,
            "orchestration_mode":  self.orchestration_mode,
            "recursion_depth":     self.recursion_depth,
            "active_agents":       self.active_agents,
            "urgency_mode":        self.urgency_mode,
            "cognitive_load":      round(self.cognitive_load, 3),
            "is_overloaded":       self.is_overloaded,
            "shed_layers":         self.shed_layers,
            "top_signal_id":       self.top_signal_id,
            "top_signal_type":     self.top_signal_type,
            "noise_ratio":         round(self.noise_ratio, 3),
            "emergent_pattern_count": self.emergent_pattern_count,
            "synergy_count":       self.synergy_count,
            "conflict_count":      self.conflict_count,
            "top_pattern_id":      self.top_pattern_id,
            "directive":           self.directive,
            "overall_urgency":     self.overall_urgency,
            "meta_confidence":     round(self.meta_confidence, 3),
            "workflow_is_stable":  self.workflow_is_stable,
            "pending_mutations":   self.pending_mutations,
            "overload_detected":   self.overload_detected,
            "safety_gates":        self.safety_gates,
            "uncertainty_flag":    self.uncertainty_flag,
            "updated_at":          datetime.fromtimestamp(self.updated_at, tz=timezone.utc).isoformat(),
            "is_stale":            self.is_stale,
            "source_layers":       self.source_layers,
            "explanation":         self.explanation,
        }


@dataclass
class StateUpdate:
    source:     str
    field:      str
    old_value:  Any
    new_value:  Any
    timestamp:  float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source":    self.source,
            "field":     self.field,
            "old_value": str(self.old_value)[:100],
            "new_value": str(self.new_value)[:100],
            "timestamp": datetime.fromtimestamp(self.timestamp, tz=timezone.utc).isoformat(),
        }


class CognitiveStateEngine:
    """In-memory live cognitive state with async-safe mutations."""

    def __init__(self) -> None:
        self._state: CognitiveSnapshot = CognitiveSnapshot(
            snapshot_id="initial",
            channel_id=None,
            platform=None,
        )
        self._lock  = asyncio.Lock()
        self._history: List[StateUpdate] = []
        self._snap_counter = 0

    def _new_snap_id(self) -> str:
        self._snap_counter += 1
        return f"snap_{self._snap_counter:04d}"

    async def update(self, source: str, updates: Dict[str, Any]) -> CognitiveSnapshot:
        """Apply a partial state update from a source layer."""
        async with self._lock:
            for field_name, new_val in updates.items():
                old_val = getattr(self._state, field_name, None)
                if old_val != new_val:
                    self._history.append(StateUpdate(
                        source=source, field=field_name,
                        old_value=old_val, new_value=new_val,
                    ))
                    setattr(self._state, field_name, new_val)

            # Track source layers
            if source not in self._state.source_layers:
                self._state.source_layers.append(source)

            self._state.snapshot_id = self._new_snap_id()
            self._state.updated_at = time.time()
            self._state.is_stale = False

            # Trim history
            if len(self._history) > _MAX_UPDATE_HISTORY:
                self._history = self._history[-_MAX_UPDATE_HISTORY:]

            logger.debug(
                "[LiveState] update source=%s fields=%d snap=%s",
                source, len(updates), self._state.snapshot_id,
            )
            return self._state

    def snapshot(self) -> CognitiveSnapshot:
        """Non-blocking current state read with staleness check."""
        age = time.time() - self._state.updated_at
        self._state.is_stale = age > _STATE_TTL_SECONDS
        return self._state

    def history(self, limit: int = 20) -> List[Dict[str, Any]]:
        return [u.to_dict() for u in self._history[-limit:]]

    def reset(self, channel_id: Optional[str] = None, platform: Optional[str] = None) -> None:
        self._state = CognitiveSnapshot(
            snapshot_id=self._new_snap_id(),
            channel_id=channel_id,
            platform=platform,
        )
        self._history.clear()
        logger.info("[LiveState] reset for channel=%s", channel_id)


# ── Module-level singleton ─────────────────────────────────────────────────────

_engine: Optional[CognitiveStateEngine] = None


def get_engine() -> CognitiveStateEngine:
    global _engine
    if _engine is None:
        _engine = CognitiveStateEngine()
    return _engine


async def apply(source: str, updates: Dict[str, Any]) -> CognitiveSnapshot:
    return await get_engine().update(source, updates)


def current() -> CognitiveSnapshot:
    return get_engine().snapshot()
