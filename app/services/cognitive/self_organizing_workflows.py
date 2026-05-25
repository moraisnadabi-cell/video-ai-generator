"""
Self-Organizing Workflow Engine — adaptive workflow restructuring.

Dynamically reorganizes execution workflows based on performance feedback,
signal changes, and strategic priority shifts. Mutations are safe, reversible,
and fully explainable.

Design:
  - Pure restructuring: no DB access
  - Mutation safety: every change produces a diff with rollback info
  - Replay-safe: mutations are idempotent given the same input
  - Rollback support: original workflow preserved in mutation record
  - Anti-thrash: mutations below improvement threshold are suppressed
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MIN_IMPROVEMENT_THRESHOLD = 0.05     # suppress mutation if improvement < 5%
_MAX_MUTATIONS_PER_CYCLE   = 4        # cap mutations per reorganization cycle
_ROLLBACK_SAFE             = True     # always preserve original for rollback


class MutationType:
    REORDER      = "reorder"        # change stage execution order
    PARALLELIZE  = "parallelize"    # make sequential stages parallel
    SKIP         = "skip"           # remove underperforming stage
    INSERT       = "insert"         # add a stage between existing ones
    PRIORITIZE   = "prioritize"     # elevate a stage's priority


@dataclass
class WorkflowMutation:
    mutation_id:   str
    mutation_type: str
    target_stage:  str
    description:   str
    before_state:  Dict[str, Any]
    after_state:   Dict[str, Any]
    estimated_improvement_pct: float
    rationale:     str
    rollback_info: str
    safe_to_apply: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mutation_id":          self.mutation_id,
            "mutation_type":        self.mutation_type,
            "target_stage":         self.target_stage,
            "description":          self.description,
            "before_state":         self.before_state,
            "after_state":          self.after_state,
            "estimated_improvement_pct": round(self.estimated_improvement_pct, 2),
            "rationale":            self.rationale,
            "rollback_info":        self.rollback_info,
            "safe_to_apply":        self.safe_to_apply,
        }


@dataclass
class ReorganizationPlan:
    plan_id:           str
    channel_id:        str
    original_workflow: List[str]
    proposed_workflow: List[str]
    mutations:         List[WorkflowMutation] = field(default_factory=list)
    applied_mutations: int = 0
    suppressed_mutations: int = 0
    total_improvement_pct: float = 0.0
    is_stable:         bool = True     # True = no mutations applied (already optimal)
    rollback_available: bool = _ROLLBACK_SAFE
    explanation:       str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id":               self.plan_id,
            "channel_id":            self.channel_id,
            "original_workflow":     self.original_workflow,
            "proposed_workflow":     self.proposed_workflow,
            "mutations":             [m.to_dict() for m in self.mutations],
            "applied_mutations":     self.applied_mutations,
            "suppressed_mutations":  self.suppressed_mutations,
            "total_improvement_pct": round(self.total_improvement_pct, 2),
            "is_stable":             self.is_stable,
            "rollback_available":    self.rollback_available,
            "explanation":           self.explanation,
        }


# ── Mutation factories ────────────────────────────────────────────────────────

_mut_counter = 0

def _mid() -> str:
    global _mut_counter
    _mut_counter += 1
    return f"mut_{_mut_counter:04d}"


def _reorder_mutation(
    stage_a: str,
    stage_b: str,
    current_order: List[str],
    improvement: float,
    rationale: str,
) -> WorkflowMutation:
    new_order = current_order[:]
    idx_a, idx_b = new_order.index(stage_a), new_order.index(stage_b)
    new_order[idx_a], new_order[idx_b] = new_order[idx_b], new_order[idx_a]
    return WorkflowMutation(
        mutation_id=_mid(),
        mutation_type=MutationType.REORDER,
        target_stage=stage_a,
        description=f"Move {stage_a} before {stage_b}.",
        before_state={"order": current_order[:]},
        after_state={"order": new_order},
        estimated_improvement_pct=improvement,
        rationale=rationale,
        rollback_info=f"Swap back: move {stage_a} to position {idx_a}.",
        safe_to_apply=improvement >= _MIN_IMPROVEMENT_THRESHOLD,
    )


def _parallelize_mutation(
    stage_a: str,
    stage_b: str,
    improvement: float,
    rationale: str,
) -> WorkflowMutation:
    return WorkflowMutation(
        mutation_id=_mid(),
        mutation_type=MutationType.PARALLELIZE,
        target_stage=stage_a,
        description=f"Run {stage_a} and {stage_b} in parallel.",
        before_state={"sequential": [stage_a, stage_b]},
        after_state={"parallel": [stage_a, stage_b]},
        estimated_improvement_pct=improvement,
        rationale=rationale,
        rollback_info=f"Revert to sequential: {stage_a} → {stage_b}.",
        safe_to_apply=improvement >= _MIN_IMPROVEMENT_THRESHOLD,
    )


def _skip_mutation(
    stage: str,
    improvement: float,
    rationale: str,
) -> WorkflowMutation:
    return WorkflowMutation(
        mutation_id=_mid(),
        mutation_type=MutationType.SKIP,
        target_stage=stage,
        description=f"Skip {stage} this cycle.",
        before_state={"status": "active"},
        after_state={"status": "skipped"},
        estimated_improvement_pct=improvement,
        rationale=rationale,
        rollback_info=f"Re-enable {stage} in next cycle.",
        safe_to_apply=improvement >= _MIN_IMPROVEMENT_THRESHOLD,
    )


# ── Reorganization logic ──────────────────────────────────────────────────────

def _generate_mutations(
    workflow: List[str],
    ctx: Dict[str, Any],
) -> List[WorkflowMutation]:
    mutations: List[WorkflowMutation] = []
    urgency  = ctx.get("urgency", "low")
    velocity = ctx.get("growth_velocity", "steady")
    health   = ctx.get("health_score", 1.0)
    risk     = ctx.get("risk_level", "low")

    # Rule 1: Under operational overload, parallelize analytics + realtime
    if (health < 0.70
            and "analytics_collection" in workflow
            and "intelligence_analysis" in workflow):
        idx_a = workflow.index("analytics_collection")
        idx_i = workflow.index("intelligence_analysis")
        if idx_i == idx_a + 1:   # currently sequential
            mutations.append(_parallelize_mutation(
                "analytics_collection", "intelligence_analysis",
                improvement=0.15,
                rationale=(
                    f"Health {health:.0%} < 0.70. analytics + intelligence have no data dependency "
                    "and can safely run in parallel to reduce total latency."
                ),
            ))

    # Rule 2: Under high risk, move retention_optimization to first position
    if (risk in ("high", "critical")
            and "optimization_loop" in workflow
            and workflow.index("optimization_loop") > 0):
        mutations.append(_reorder_mutation(
            "optimization_loop", workflow[0], workflow,
            improvement=0.20,
            rationale=(
                f"Risk={risk}. Retention optimization should execute first to "
                "stabilize completion rate before any scaling actions."
            ),
        ))

    # Rule 3: Skip diversify stage when urgency is critical
    if urgency == "critical" and "diversify" in workflow:
        mutations.append(_skip_mutation(
            "diversify", improvement=0.10,
            rationale="Critical urgency: skip long-horizon diversification to free resources.",
        ))

    # Rule 4: Accelerate trend capture when velocity is accelerating
    if (velocity == "accelerating"
            and "trend_capture" in workflow
            and "strategy_planning" in workflow):
        tc_idx = workflow.index("trend_capture")
        sp_idx = workflow.index("strategy_planning")
        if tc_idx > sp_idx:
            mutations.append(_reorder_mutation(
                "trend_capture", "strategy_planning", workflow,
                improvement=0.12,
                rationale=(
                    "Growth is accelerating. Move trend_capture before strategy_planning "
                    "so strategy can incorporate live momentum signals."
                ),
            ))

    return mutations[:_MAX_MUTATIONS_PER_CYCLE]


# ── Public API ─────────────────────────────────────────────────────────────────

def reorganize(
    channel_id: str,
    workflow: List[str],
    context: Optional[Dict[str, Any]] = None,
) -> ReorganizationPlan:
    """
    Propose adaptive workflow mutations.
    Returns ReorganizationPlan (pure, no DB writes).
    All mutations include rollback info and safety assessment.
    """
    import uuid
    plan_id = str(uuid.uuid4())[:8]
    ctx = context or {}

    mutations = _generate_mutations(workflow, ctx)

    # Separate safe vs suppressed
    safe_mutations = [m for m in mutations if m.safe_to_apply]
    suppressed     = [m for m in mutations if not m.safe_to_apply]

    # Build proposed workflow from safe reorder mutations
    proposed = workflow[:]
    for m in safe_mutations:
        if m.mutation_type == MutationType.REORDER:
            proposed = m.after_state.get("order", proposed)

    total_improvement = sum(m.estimated_improvement_pct for m in safe_mutations)
    is_stable = len(safe_mutations) == 0

    return ReorganizationPlan(
        plan_id=plan_id,
        channel_id=channel_id,
        original_workflow=workflow,
        proposed_workflow=proposed,
        mutations=mutations,
        applied_mutations=len(safe_mutations),
        suppressed_mutations=len(suppressed),
        total_improvement_pct=total_improvement,
        is_stable=is_stable,
        rollback_available=True,
        explanation=(
            f"Workflow reorganization {plan_id}: "
            f"{len(safe_mutations)} mutation(s) proposed "
            f"(est. {total_improvement:.0%} improvement). "
            f"{len(suppressed)} suppressed (below threshold). "
            + ("No changes needed — workflow is optimal." if is_stable else
               f"Proposed: {' → '.join(proposed[:5])}{'...' if len(proposed) > 5 else ''}.")
        ),
    )
