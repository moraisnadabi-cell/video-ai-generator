"""Records and retrieves failure patterns to prevent recurrence."""
from __future__ import annotations
import uuid
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone

_MAX_RECORDS = 500


@dataclass
class FailureRecord:
    failure_id: str
    source_id: str
    failure_type: str
    domain: str
    description: str
    root_cause: str
    lesson: str
    prevention_hint: str
    severity: float
    payload: dict
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class FailureMemorySystem:
    def __init__(self) -> None:
        self._records: list[FailureRecord] = []
        self._lock = asyncio.Lock()

    async def record_failure(
        self,
        source_id: str,
        failure_type: str,
        domain: str,
        description: str,
        root_cause: str,
        lesson: str,
        prevention_hint: str,
        severity: float,
        payload: dict,
    ) -> FailureRecord:
        async with self._lock:
            fr = FailureRecord(
                failure_id=str(uuid.uuid4()),
                source_id=source_id,
                failure_type=failure_type,
                domain=domain,
                description=description,
                root_cause=root_cause,
                lesson=lesson,
                prevention_hint=prevention_hint,
                severity=severity,
                payload=payload,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
            self._records.append(fr)
            if len(self._records) > _MAX_RECORDS:
                self._records.pop(0)
            return fr

    async def lookup(self, domain: str | None = None, failure_type: str | None = None, limit: int = 50) -> list[FailureRecord]:
        async with self._lock:
            results = self._records
            if domain:
                results = [r for r in results if r.domain == domain]
            if failure_type:
                results = [r for r in results if r.failure_type == failure_type]
            return results[:limit]

    def state(self) -> dict:
        by_type: dict[str, int] = {}
        for r in self._records:
            by_type[r.failure_type] = by_type.get(r.failure_type, 0) + 1
        return {"total_failures": len(self._records), "by_type": by_type}


_fms = FailureMemorySystem()


def get_failure_memory() -> FailureMemorySystem:
    return _fms
