"""
Live Evolution State Engine — real-time evolution state tracker.

Maintains an in-memory snapshot of the current evolution cycle state,
updated by each evolution engine run. Exposes low-latency reads for
API endpoints and the evolution coordinator.

Design:
  - Stateful singleton: LiveEvolutionEngine (module-level instance)
  - Thread-safe: asyncio.Lock for all mutations
  - Staleness detection: state older than TTL is flagged
  - Explainable: source tracking per update
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_STATE_TTL_SECONDS  = 600        # state older than 10 min is stale (evolution is slower)
_MAX_UPDATE_HISTORY = 30


@dataclass
class EvolutionSnapshot:
    snapshot_id:       str
    channel_id:        Optional[str]
    platform:          Optional[str]

    # Cycle state
    cycle_active:      bool = False
    current_generation: int = 1
    cycles_completed:  int = 0
    last_cycle_at:     Optional[float] = None

    # Fitness
    overall_fitness:   float = 0.0
    health_grade:      str = "C"
    weak_dimensions:   List[str] = field(default_factory=list)
    strong_dimensions: List[str] = field(default_factory=list)

    # Mutations
    pending_mutations:  int = 0
    applied_mutations:  int = 0
    suppressed_mutations: int = 0
    mutations_blocked:  int = 0

    # Learning
    learning_progress:    float = 0.0
    diminishing_returns:  bool = False

    # Systems
    weak_systems:      List[str] = field(default_factory=list)
    strong_systems:    List[str] = field(default_factory=list)

    # Calibration
    last_calibration_sensitivity: str = "none"
    calibration_applied_count:    int = 0

    # Strategy
    active_strategy_patterns: List[str] = field(default_factory=list)
    deprecated_patterns:      List[str] = field(default_factory=list)
    strategy_generation:      int = 1

    # Safety
    cooldown_active:   bool = False
    cooldown_until:    Optional[float] = None
    anti_runaway_depth: int = 0

    # Meta
    overall_confidence: float = 0.0
    uncertainty_flag:   bool = False
    explanation:        str = ""

    updated_at:         float = field(default_factory=time.time)
    is_stale:           bool = False
    source_layers:      List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "snapshot_id":          self.snapshot_id,
            "channel_id":           self.channel_id,
            "platform":             self.platform,
            "cycle_active":         self.cycle_active,
            "current_generation":   self.current_generation,
            "cycles_completed":     self.cycles_completed,
            "last_cycle_at":        (
                datetime.fromtimestamp(self.last_cycle_at, tz=timezone.utc).isoformat()
                if self.last_cycle_at else None
            ),
            "overall_fitness":      round(self.overall_fitness, 3),
            "health_grade":         self.health_grade,
            "weak_dimensions":      self.weak_dimensions,
            "strong_dimensions":    self.strong_dimensions,
            "pending_mutations":    self.pending_mutations,
            "applied_mutations":    self.applied_mutations,
            "suppressed_mutations": self.suppressed_mutations,
            "mutations_blocked":    self.mutations_blocked,
            "learning_progress":    round(self.learning_progress, 3),
            "diminishing_returns":  self.diminishing_returns,
            "weak_systems":         self.weak_systems,
            "strong_systems":       self.strong_systems,
            "last_calibration_sensitivity": self.last_calibration_sensitivity,
            "calibration_applied_count":    self.calibration_applied_count,
            "active_strategy_patterns":     self.active_strategy_patterns,
            "deprecated_patterns":          self.deprecated_patterns,
            "strategy_generation":          self.strategy_generation,
            "cooldown_active":      self.cooldown_active,
            "cooldown_until":       (
                datetime.fromtimestamp(self.cooldown_until, tz=timezone.utc).isoformat()
                if self.cooldown_until else None
            ),
            "anti_runaway_depth":   self.anti_runaway_depth,
            "overall_confidence":   round(self.overall_confidence, 3),
            "uncertainty_flag":     self.uncertainty_flag,
            "explanation":          self.explanation,
            "updated_at":           datetime.fromtimestamp(self.updated_at, tz=timezone.utc).isoformat(),
            "is_stale":             self.is_stale,
            "source_layers":        self.source_layers,
        }


@dataclass
class EvolutionStateUpdate:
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


class LiveEvolutionEngine:
    """In-memory live evolution state with async-safe mutations."""

    def __init__(self) -> None:
        self._state: EvolutionSnapshot = EvolutionSnapshot(
            snapshot_id="initial",
            channel_id=None,
            platform=None,
        )
        self._lock    = asyncio.Lock()
        self._history: List[EvolutionStateUpdate] = []
        self._counter = 0

    def _new_snap_id(self) -> str:
        self._counter += 1
        return f"esnap_{self._counter:04d}"

    async def update(self, source: str, updates: Dict[str, Any]) -> EvolutionSnapshot:
        """Apply a partial state update from an evolution engine."""
        async with self._lock:
            for field_name, new_val in updates.items():
                old_val = getattr(self._state, field_name, None)
                if old_val != new_val:
                    self._history.append(EvolutionStateUpdate(
                        source=source, field=field_name,
                        old_value=old_val, new_value=new_val,
                    ))
                    setattr(self._state, field_name, new_val)

            if source not in self._state.source_layers:
                self._state.source_layers.append(source)

            self._state.snapshot_id = self._new_snap_id()
            self._state.updated_at  = time.time()
            self._state.is_stale    = False

            if len(self._history) > _MAX_UPDATE_HISTORY:
                self._history = self._history[-_MAX_UPDATE_HISTORY:]

            logger.debug(
                "[LiveEvolution] update source=%s fields=%d snap=%s",
                source, len(updates), self._state.snapshot_id,
            )
            return self._state

    def snapshot(self) -> EvolutionSnapshot:
        """Non-blocking current state read with staleness check."""
        age = time.time() - self._state.updated_at
        self._state.is_stale = age > _STATE_TTL_SECONDS
        return self._state

    def history(self, limit: int = 20) -> List[Dict[str, Any]]:
        return [u.to_dict() for u in self._history[-limit:]]

    def is_in_cooldown(self, cooldown_seconds: float) -> bool:
        if self._state.cooldown_until is None:
            return False
        return time.time() < self._state.cooldown_until

    async def start_cooldown(self, cooldown_seconds: float) -> None:
        """Engage cooldown period after a mutation cycle."""
        until = time.time() + cooldown_seconds
        await self.update("cooldown", {
            "cooldown_active": True,
            "cooldown_until":  until,
        })

    async def end_cooldown(self) -> None:
        await self.update("cooldown", {
            "cooldown_active": False,
            "cooldown_until":  None,
        })

    def reset(self, channel_id: Optional[str] = None, platform: Optional[str] = None) -> None:
        self._state = EvolutionSnapshot(
            snapshot_id=self._new_snap_id(),
            channel_id=channel_id,
            platform=platform,
        )
        self._history.clear()
        logger.info("[LiveEvolution] reset for channel=%s", channel_id)


# ── Module-level singleton ─────────────────────────────────────────────────────

_engine: Optional[LiveEvolutionEngine] = None


def get_engine() -> LiveEvolutionEngine:
    global _engine
    if _engine is None:
        _engine = LiveEvolutionEngine()
    return _engine


async def apply(source: str, updates: Dict[str, Any]) -> EvolutionSnapshot:
    return await get_engine().update(source, updates)


def current() -> EvolutionSnapshot:
    return get_engine().snapshot()


def is_in_cooldown(cooldown_seconds: float = 600.0) -> bool:
    return get_engine().is_in_cooldown(cooldown_seconds)
