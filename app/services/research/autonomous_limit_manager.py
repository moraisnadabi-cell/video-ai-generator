"""Manages and enforces autonomy limits across research operations."""
from __future__ import annotations
import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

_DEFAULT_LIMITS = {
    "max_auto_generations": 6,
    "max_auto_campaigns": 10,
    "max_auto_experiments_per_campaign": 20,
    "min_human_review_interval_cycles": 5,
}


@dataclass
class AutonomyLimit:
    limit_id: str
    name: str
    current_value: float
    limit_value: float
    exceeded: bool
    cycles_since_review: int

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class AutonomousLimitManager:
    def __init__(self) -> None:
        self._counters: dict[str, float] = {}
        self._cycles_since_review: int = 0
        self._lock = asyncio.Lock()

    async def increment(self, counter: str, amount: float = 1.0) -> float:
        async with self._lock:
            self._counters[counter] = self._counters.get(counter, 0.0) + amount
            return self._counters[counter]

    async def reset(self, counter: str) -> None:
        async with self._lock:
            self._counters[counter] = 0.0

    async def human_review_checkpoint(self) -> None:
        async with self._lock:
            self._cycles_since_review = 0

    def check_limits(self) -> list[AutonomyLimit]:
        limits: list[AutonomyLimit] = []
        for name, lv in _DEFAULT_LIMITS.items():
            if name == "min_human_review_interval_cycles":
                cv = self._cycles_since_review
            else:
                cv = self._counters.get(name, 0.0)
            limits.append(
                AutonomyLimit(
                    limit_id=str(uuid.uuid4()),
                    name=name,
                    current_value=cv,
                    limit_value=lv,
                    exceeded=cv > lv,
                    cycles_since_review=self._cycles_since_review,
                )
            )
        return limits

    def state(self) -> dict:
        return {
            "counters": dict(self._counters),
            "cycles_since_review": self._cycles_since_review,
            "limits": [l.to_dict() for l in self.check_limits()],
        }


_limit_mgr = AutonomousLimitManager()


def get_limit_manager() -> AutonomousLimitManager:
    return _limit_mgr
