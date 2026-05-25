"""Persists and retrieves experiment results in long-term memory."""
from __future__ import annotations
import uuid
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

_MAX_RECORDS = 2000


@dataclass
class MemoryEntry:
    archive_id: str
    source_type: str
    source_id: str
    domain: str
    summary: str
    outcome: str
    confidence: float
    impact_score: float
    tags: list[str]
    payload: dict
    generation: int
    recalled_count: int
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class ExperimentationMemoryEngine:
    def __init__(self) -> None:
        self._store: list[MemoryEntry] = []
        self._lock = asyncio.Lock()

    async def archive(
        self,
        source_type: str,
        source_id: str,
        domain: str,
        summary: str,
        outcome: str,
        confidence: float,
        impact_score: float,
        tags: list[str],
        payload: dict,
        generation: int = 0,
    ) -> MemoryEntry:
        async with self._lock:
            entry = MemoryEntry(
                archive_id=str(uuid.uuid4()),
                source_type=source_type,
                source_id=source_id,
                domain=domain,
                summary=summary,
                outcome=outcome,
                confidence=confidence,
                impact_score=impact_score,
                tags=tags,
                payload=payload,
                generation=generation,
                recalled_count=0,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
            self._store.append(entry)
            if len(self._store) > _MAX_RECORDS:
                self._store.pop(0)
            return entry

    async def recall(self, domain: str | None = None, outcome: str | None = None, limit: int = 50) -> list[MemoryEntry]:
        async with self._lock:
            results = self._store
            if domain:
                results = [e for e in results if e.domain == domain]
            if outcome:
                results = [e for e in results if e.outcome == outcome]
            for e in results[:limit]:
                e.recalled_count += 1
            return results[:limit]

    def state(self) -> dict:
        total = len(self._store)
        by_outcome: dict[str, int] = {}
        for e in self._store:
            by_outcome[e.outcome] = by_outcome.get(e.outcome, 0) + 1
        return {"total_archived": total, "by_outcome": by_outcome}


_mem_engine = ExperimentationMemoryEngine()


def get_memory_engine() -> ExperimentationMemoryEngine:
    return _mem_engine
