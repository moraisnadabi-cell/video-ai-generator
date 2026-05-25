"""Handles rollback and recovery for failed experiments."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
import uuid


@dataclass
class RecoveryAction:
    action_id: str
    experiment_id: str
    strategy: str        # restore_snapshot/partial_restore/safe_default/manual_review
    steps: list[str]
    estimated_recovery_ms: float
    initiated_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def plan_recovery(experiment_id: str, rollback_state: dict, outcome: str) -> RecoveryAction:
    restorable = rollback_state.get("restorable", False)
    snapshot = rollback_state.get("snapshot", "unknown")

    if restorable and snapshot != "unknown":
        strategy = "restore_snapshot"
        steps = [
            f"Halt experiment {experiment_id}",
            f"Restore state from snapshot '{snapshot}'",
            "Validate restored state",
            "Mark experiment as rolled_back",
        ]
        est_ms = 150.0
    elif outcome == "failure":
        strategy = "partial_restore"
        steps = [
            f"Halt experiment {experiment_id}",
            "Apply partial state reversion",
            "Flag for manual review",
        ]
        est_ms = 300.0
    else:
        strategy = "safe_default"
        steps = ["Apply safe default configuration", "Log recovery event"]
        est_ms = 80.0

    return RecoveryAction(
        action_id=str(uuid.uuid4()),
        experiment_id=experiment_id,
        strategy=strategy,
        steps=steps,
        estimated_recovery_ms=est_ms,
        initiated_at=datetime.now(timezone.utc).isoformat(),
    )
