"""Manages autonomous campaign execution state."""
from __future__ import annotations
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

_MAX_CONCURRENT = 4


@dataclass
class CampaignStatus:
    campaign_id: str
    hypothesis_id: str
    status: str
    experiments_run: int
    success_count: int
    failure_count: int
    active_workers: int
    last_updated: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class AutonomousCampaignManager:
    def __init__(self) -> None:
        self._campaigns: dict[str, CampaignStatus] = {}
        self._lock = asyncio.Lock()

    async def register(self, campaign_id: str, hypothesis_id: str) -> CampaignStatus:
        async with self._lock:
            status = CampaignStatus(
                campaign_id=campaign_id,
                hypothesis_id=hypothesis_id,
                status="active",
                experiments_run=0,
                success_count=0,
                failure_count=0,
                active_workers=0,
                last_updated=datetime.now(timezone.utc).isoformat(),
            )
            self._campaigns[campaign_id] = status
            return status

    async def record_result(self, campaign_id: str, outcome: str) -> CampaignStatus | None:
        async with self._lock:
            cs = self._campaigns.get(campaign_id)
            if not cs:
                return None
            cs.experiments_run += 1
            if outcome == "success":
                cs.success_count += 1
            else:
                cs.failure_count += 1
            cs.last_updated = datetime.now(timezone.utc).isoformat()
            return cs

    async def complete(self, campaign_id: str) -> CampaignStatus | None:
        async with self._lock:
            cs = self._campaigns.get(campaign_id)
            if cs:
                cs.status = "completed"
                cs.last_updated = datetime.now(timezone.utc).isoformat()
            return cs

    def state(self) -> list[dict]:
        return [cs.to_dict() for cs in self._campaigns.values()]


_manager = AutonomousCampaignManager()


def get_manager() -> AutonomousCampaignManager:
    return _manager
