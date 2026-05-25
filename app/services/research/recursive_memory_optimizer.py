"""Optimizes memory recall by pruning stale records and re-indexing high-value entries."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class OptimizationReport:
    records_before: int
    records_after: int
    pruned: int
    promoted_to_index: int
    avg_confidence_before: float
    avg_confidence_after: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def optimize(
    records: list[dict],
    confidence_floor: float = 0.30,
    max_records: int = 500,
) -> tuple[list[dict], OptimizationReport]:
    n_before = len(records)
    confs_before = [r.get("confidence", 0.5) for r in records]
    avg_before = round(sum(confs_before) / max(1, n_before), 3)

    filtered = [r for r in records if r.get("confidence", 0.5) >= confidence_floor]

    if len(filtered) > max_records:
        filtered.sort(key=lambda r: (r.get("impact_score", 0.5) + r.get("confidence", 0.5)), reverse=True)
        filtered = filtered[:max_records]

    promoted = sum(1 for r in filtered if r.get("impact_score", 0) >= 0.75)
    confs_after = [r.get("confidence", 0.5) for r in filtered]
    avg_after = round(sum(confs_after) / max(1, len(filtered)), 3)

    report = OptimizationReport(
        records_before=n_before,
        records_after=len(filtered),
        pruned=n_before - len(filtered),
        promoted_to_index=promoted,
        avg_confidence_before=avg_before,
        avg_confidence_after=avg_after,
    )
    return filtered, report
