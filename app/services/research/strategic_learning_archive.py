"""Archives strategic learnings derived from research outcomes."""
from __future__ import annotations
import uuid
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone

_MAX_ARCHIVE = 1000


@dataclass
class StrategicLearning:
    learning_id: str
    domain: str
    source_id: str
    learning_type: str   # pattern/principle/anti_pattern/breakthrough
    title: str
    insight: str
    applicability: float
    confidence: float
    tags: list[str]
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class StrategicLearningArchive:
    def __init__(self) -> None:
        self._archive: list[StrategicLearning] = []
        self._lock = asyncio.Lock()

    async def store(
        self,
        domain: str,
        source_id: str,
        learning_type: str,
        title: str,
        insight: str,
        applicability: float,
        confidence: float,
        tags: list[str],
    ) -> StrategicLearning:
        async with self._lock:
            sl = StrategicLearning(
                learning_id=str(uuid.uuid4()),
                domain=domain,
                source_id=source_id,
                learning_type=learning_type,
                title=title,
                insight=insight,
                applicability=applicability,
                confidence=confidence,
                tags=tags,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
            self._archive.append(sl)
            if len(self._archive) > _MAX_ARCHIVE:
                self._archive.pop(0)
            return sl

    async def query(self, domain: str | None = None, learning_type: str | None = None, limit: int = 50) -> list[StrategicLearning]:
        async with self._lock:
            results = self._archive
            if domain:
                results = [l for l in results if l.domain == domain]
            if learning_type:
                results = [l for l in results if l.learning_type == learning_type]
            return results[:limit]

    def state(self) -> dict:
        by_type: dict[str, int] = {}
        for l in self._archive:
            by_type[l.learning_type] = by_type.get(l.learning_type, 0) + 1
        return {"total": len(self._archive), "by_type": by_type}


_archive = StrategicLearningArchive()


def get_archive() -> StrategicLearningArchive:
    return _archive
