"""Adapts research optimization strategy in real-time based on feedback."""
from __future__ import annotations
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone

_ADAPTATION_COOLDOWN_S = 60


@dataclass
class AdaptationEvent:
    event_id: str
    trigger: str
    adaptation_type: str
    old_weight: float
    new_weight: float
    reason: str
    applied_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


import uuid


class AdaptiveResearchOptimizer:
    def __init__(self) -> None:
        self._weights = {
            "novelty": 0.20,
            "testability": 0.25,
            "strategic_value": 0.30,
            "confidence": 0.25,
        }
        self._events: list[AdaptationEvent] = []
        self._last_adapted: float = 0.0
        self._lock = asyncio.Lock()

    async def adapt(self, feedback: dict) -> AdaptationEvent | None:
        import time
        async with self._lock:
            now = time.monotonic()
            if now - self._last_adapted < _ADAPTATION_COOLDOWN_S:
                return None
            trigger = feedback.get("trigger", "manual")
            if feedback.get("low_novelty"):
                old = self._weights["novelty"]
                self._weights["novelty"] = min(0.40, old + 0.05)
                self._weights["confidence"] = max(0.10, self._weights["confidence"] - 0.05)
                ev = AdaptationEvent(
                    event_id=str(uuid.uuid4()), trigger=trigger,
                    adaptation_type="boost_novelty_weight",
                    old_weight=old, new_weight=self._weights["novelty"],
                    reason="Low novelty signal detected.",
                    applied_at=datetime.now(timezone.utc).isoformat(),
                )
            elif feedback.get("low_testability"):
                old = self._weights["testability"]
                self._weights["testability"] = min(0.40, old + 0.05)
                self._weights["strategic_value"] = max(0.10, self._weights["strategic_value"] - 0.05)
                ev = AdaptationEvent(
                    event_id=str(uuid.uuid4()), trigger=trigger,
                    adaptation_type="boost_testability_weight",
                    old_weight=old, new_weight=self._weights["testability"],
                    reason="Low testability signal detected.",
                    applied_at=datetime.now(timezone.utc).isoformat(),
                )
            else:
                return None

            self._events.append(ev)
            self._last_adapted = now
            return ev

    def current_weights(self) -> dict:
        return dict(self._weights)

    def events(self) -> list[dict]:
        return [e.to_dict() for e in self._events]


_optimizer = AdaptiveResearchOptimizer()


def get_adaptive_optimizer() -> AdaptiveResearchOptimizer:
    return _optimizer
