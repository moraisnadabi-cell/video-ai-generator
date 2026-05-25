"""
Campaign Execution Engine — strategic campaign workflow coordinator.

Sequences campaign execution, manages rollout timing, and tracks
campaign state across its full lifecycle.

Design:
  - Pure execution planning: no DB access
  - Timing-aware: respects platform upload cadences
  - State machine: pending → scheduled → executing → done | paused | failed
  - Approval gate: campaigns never auto-publish without human approval flag
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MIN_GAP_HOURS_BETWEEN_UPLOADS = 4     # never schedule uploads closer than this
_MAX_DAILY_UPLOADS: Dict[str, int] = {
    "tiktok": 4, "youtube": 2, "instagram": 3, "default": 2,
}
# All campaigns require human approval before execution starts
_APPROVAL_REQUIRED = True


class CampaignState(str, Enum):
    PENDING   = "pending"
    SCHEDULED = "scheduled"
    EXECUTING = "executing"
    PAUSED    = "paused"
    DONE      = "done"
    FAILED    = "failed"
    AWAITING_APPROVAL = "awaiting_approval"


@dataclass
class UploadSlot:
    slot_index:      int
    campaign_id:     str
    video_sequence:  int
    platform:        str
    scheduled_at:    datetime
    hook_style:      str
    cta_type:        str
    theme:           str
    duration_target_seconds: int
    approved:        bool = False
    executed:        bool = False
    notes:           str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "slot_index":              self.slot_index,
            "campaign_id":             self.campaign_id,
            "video_sequence":          self.video_sequence,
            "platform":                self.platform,
            "scheduled_at":            self.scheduled_at.isoformat(),
            "hook_style":              self.hook_style,
            "cta_type":                self.cta_type,
            "theme":                   self.theme,
            "duration_target_seconds": self.duration_target_seconds,
            "approved":                self.approved,
            "executed":                self.executed,
            "notes":                   self.notes,
        }


@dataclass
class CampaignExecution:
    campaign_id:      str
    channel_id:       str
    platform:         str
    state:            CampaignState = CampaignState.AWAITING_APPROVAL
    upload_slots:     List[UploadSlot] = field(default_factory=list)
    total_uploads:    int = 0
    completed_uploads: int = 0
    pending_uploads:  int = 0
    approval_required: bool = _APPROVAL_REQUIRED
    rollout_start:    Optional[datetime] = None
    rollout_end:      Optional[datetime] = None
    daily_limit:      int = 2
    gap_hours:        float = _MIN_GAP_HOURS_BETWEEN_UPLOADS
    explanation:      str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "campaign_id":      self.campaign_id,
            "channel_id":       self.channel_id,
            "platform":         self.platform,
            "state":            self.state.value,
            "upload_slots":     [s.to_dict() for s in self.upload_slots],
            "total_uploads":    self.total_uploads,
            "completed_uploads": self.completed_uploads,
            "pending_uploads":  self.pending_uploads,
            "approval_required": self.approval_required,
            "rollout_start":    self.rollout_start.isoformat() if self.rollout_start else None,
            "rollout_end":      self.rollout_end.isoformat() if self.rollout_end else None,
            "daily_limit":      self.daily_limit,
            "gap_hours":        self.gap_hours,
            "explanation":      self.explanation,
        }


# ── Slot scheduler ────────────────────────────────────────────────────────────

def _schedule_slots(
    campaign_id: str,
    platform: str,
    videos: List[Dict[str, Any]],
    start_at: datetime,
    gap_hours: float,
    daily_limit: int,
) -> List[UploadSlot]:
    """Distribute video slots over time respecting gap and daily limits."""
    slots: List[UploadSlot] = []
    current_dt = start_at
    uploads_today = 0
    day_marker = current_dt.date()

    for i, video in enumerate(videos):
        # Advance day if daily limit reached
        if uploads_today >= daily_limit:
            next_day = datetime(
                current_dt.year, current_dt.month, current_dt.day,
                9, 0, 0, tzinfo=timezone.utc,
            ) + timedelta(days=1)
            current_dt = next_day
            uploads_today = 0
            day_marker = current_dt.date()

        # Enforce minimum gap
        if i > 0:
            min_next = slots[-1].scheduled_at + timedelta(hours=gap_hours)
            if current_dt < min_next:
                current_dt = min_next

        if current_dt.date() != day_marker:
            uploads_today = 0
            day_marker = current_dt.date()

        slots.append(UploadSlot(
            slot_index=i,
            campaign_id=campaign_id,
            video_sequence=video.get("sequence_position", i + 1),
            platform=platform,
            scheduled_at=current_dt,
            hook_style=video.get("hook_style", "bold_statement"),
            cta_type=video.get("cta_type", "follow_for_more"),
            theme=video.get("theme", "general"),
            duration_target_seconds=video.get("duration_target_seconds", 45),
            approved=False,
            executed=False,
            notes=video.get("notes", ""),
        ))

        uploads_today += 1
        current_dt = current_dt + timedelta(hours=gap_hours)

    return slots


# ── Public API ────────────────────────────────────────────────────────────────

def schedule(
    campaign_id: str,
    channel_id: str,
    platform: str,
    videos: List[Dict[str, Any]],
    start_at: Optional[datetime] = None,
    context: Optional[Dict[str, Any]] = None,
) -> CampaignExecution:
    """
    Build a campaign execution schedule with upload slots.
    Returns CampaignExecution (pure, no DB writes).
    All slots start as unapproved — human approval required before execution.
    """
    now = datetime.now(timezone.utc)
    rollout_start = start_at or (now + timedelta(hours=24))  # default: start tomorrow
    daily_limit   = _MAX_DAILY_UPLOADS.get(platform.lower(), _MAX_DAILY_UPLOADS["default"])
    gap_hours     = _MIN_GAP_HOURS_BETWEEN_UPLOADS

    slots = _schedule_slots(
        campaign_id=campaign_id,
        platform=platform,
        videos=videos,
        start_at=rollout_start,
        gap_hours=gap_hours,
        daily_limit=daily_limit,
    )
    rollout_end = slots[-1].scheduled_at if slots else rollout_start

    exec_plan = CampaignExecution(
        campaign_id=campaign_id,
        channel_id=channel_id,
        platform=platform,
        state=CampaignState.AWAITING_APPROVAL,
        upload_slots=slots,
        total_uploads=len(slots),
        completed_uploads=0,
        pending_uploads=len(slots),
        approval_required=_APPROVAL_REQUIRED,
        rollout_start=rollout_start,
        rollout_end=rollout_end,
        daily_limit=daily_limit,
        gap_hours=gap_hours,
        explanation=(
            f"Campaign {campaign_id}: {len(slots)} uploads scheduled "
            f"({rollout_start.strftime('%Y-%m-%d')} → {rollout_end.strftime('%Y-%m-%d')}). "
            f"Daily limit: {daily_limit}. Min gap: {gap_hours}h. "
            f"APPROVAL REQUIRED before execution starts."
        ),
    )

    logger.debug(
        "[CampaignExecutor] campaign=%s slots=%d start=%s end=%s",
        campaign_id, len(slots),
        rollout_start.strftime("%Y-%m-%d %H:%M"),
        rollout_end.strftime("%Y-%m-%d %H:%M"),
    )
    return exec_plan


def approve(execution: CampaignExecution, approved_slot_indices: Optional[List[int]] = None) -> CampaignExecution:
    """
    Mark slots as approved. If approved_slot_indices is None, approves all.
    Returns updated CampaignExecution (mutates in place — caller persists).
    """
    indices = set(approved_slot_indices) if approved_slot_indices is not None else None
    for slot in execution.upload_slots:
        if indices is None or slot.slot_index in indices:
            slot.approved = True

    all_approved = all(s.approved for s in execution.upload_slots)
    if all_approved:
        execution.state = CampaignState.SCHEDULED
        execution.explanation = (
            execution.explanation + " All slots approved — campaign SCHEDULED."
        )
    else:
        approved_count = sum(1 for s in execution.upload_slots if s.approved)
        execution.explanation = (
            execution.explanation +
            f" {approved_count}/{execution.total_uploads} slots approved."
        )
    return execution
