"""Aggregates telemetry across all research subsystems."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from app.services.research.experimentation_memory_engine import get_memory_engine
from app.services.research.failure_memory_system import get_failure_memory
from app.services.research.strategic_learning_archive import get_archive
from app.services.research.experiment_indexing_engine import get_indexer
from app.services.research.autonomous_campaign_manager import get_manager
from app.services.research.experiment_priority_manager import get_priority_manager


@dataclass
class ResearchTelemetrySnapshot:
    snapshot_id: str
    memory_state: dict
    failure_state: dict
    learning_state: dict
    index_stats: dict
    campaign_state: list[dict]
    queue_snapshot: dict
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def collect() -> ResearchTelemetrySnapshot:
    return ResearchTelemetrySnapshot(
        snapshot_id=str(uuid.uuid4()),
        memory_state=get_memory_engine().state(),
        failure_state=get_failure_memory().state(),
        learning_state=get_archive().state(),
        index_stats=get_indexer().stats(),
        campaign_state=get_manager().state(),
        queue_snapshot=get_priority_manager().snapshot().to_dict(),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
