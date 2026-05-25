"""
Cognitive Autonomous Coordination Layer — API routes (Phase 12).

GET  /cognitive/state
GET  /cognitive/attention
GET  /cognitive/routes
GET  /cognitive/emergent-patterns
GET  /cognitive/meta-consensus
GET  /cognitive/orchestration
POST /cognitive/rebalance
GET  /cognitive/live-coordination

Safety:
  - Recursion depth capped at 3 (enforced in orchestrator)
  - Overload protection: conservative mode auto-engaged when health < 0.80
  - All service calls are pure (no DB writes inside services)
  - DB persistence is handled only in routes
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.cognitive.sessions import (
    AgentRouteRecord,
    AttentionAllocationRecord,
    CognitiveSession,
    EmergentPatternRecord,
    MetaConsensusRecord,
    OrchestrationDecision,
)
from app.schemas.cognitive.responses import (
    AttentionAllocationOut,
    AttentionSignalOut,
    CognitiveSnapshotOut,
    EmergentCoordinationOut,
    EmergentPatternOut,
    LiveCoordinationOut,
    MetaConsensusOut,
    OrchestrationPlanOut,
    RebalanceRequest,
    ReorganizationPlanOut,
    RoutingPlanOut,
)
from app.services.cognitive import (
    agent_router,
    attention_allocator,
    cognitive_orchestrator,
    emergent_coordination,
    live_state,
    meta_consensus,
    self_organizing_workflows,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/cognitive", tags=["Cognitive"])


# ── Helpers ───────────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _default_context(channel_id: str, platform: str) -> Dict[str, Any]:
    return {
        "channel_id":      channel_id,
        "platform":        platform,
        "health_score":    1.0,
        "urgency":         "low",
        "base_confidence": 0.60,
    }


def _default_signals() -> List[Dict[str, Any]]:
    return [
        {
            "signal_id":   "sig_default",
            "source":      "system",
            "signal_type": "trend",
            "raw_score":   0.50,
            "urgency":     "low",
            "confidence":  0.60,
        }
    ]


def _orchestration_to_out(plan: cognitive_orchestrator.OrchestrationPlan) -> OrchestrationPlanOut:
    from app.schemas.cognitive.responses import LayerActivationOut
    return OrchestrationPlanOut(
        plan_id=plan.plan_id,
        channel_id=plan.channel_id,
        platform=plan.platform,
        activations=[
            LayerActivationOut(
                layer=a.layer.value,
                activated=a.activated,
                priority=a.priority,
                confidence=a.confidence,
                rationale=a.rationale,
                estimated_ms=a.estimated_ms,
            )
            for a in plan.activations
        ],
        active_layers=plan.active_layers,
        skipped_layers=plan.skipped_layers,
        orchestration_mode=plan.orchestration_mode,
        recursion_depth=plan.recursion_depth,
        overload_detected=plan.overload_detected,
        safety_gates_triggered=plan.safety_gates_triggered,
        estimated_total_ms=plan.estimated_total_ms,
        confidence=plan.confidence,
        explanation=plan.explanation,
    )


def _routing_to_out(plan: agent_router.RoutingPlan) -> RoutingPlanOut:
    from app.schemas.cognitive.responses import AgentRouteOut
    return RoutingPlanOut(
        route_id=plan.route_id,
        channel_id=plan.channel_id,
        platform=plan.platform,
        routes=[
            AgentRouteOut(
                agent_id=r.agent_id,
                agent_type=r.agent_type,
                sequence=r.sequence,
                active=r.active,
                confidence=r.confidence,
                capabilities=r.capabilities,
                rationale=r.rationale,
                deduped=r.deduped,
            )
            for r in plan.routes
        ],
        active_agents=plan.active_agents,
        deduped_agents=plan.deduped_agents,
        skipped_agents=plan.skipped_agents,
        parallel_groups=plan.parallel_groups,
        overall_confidence=plan.overall_confidence,
        urgency_mode=plan.urgency_mode,
        explanation=plan.explanation,
    )


def _attention_to_out(alloc: attention_allocator.AttentionAllocation) -> AttentionAllocationOut:
    return AttentionAllocationOut(
        channel_id=alloc.channel_id,
        platform=alloc.platform,
        focused_signals=[
            AttentionSignalOut(**s.to_dict()) for s in alloc.focused_signals
        ],
        suppressed_signals=[
            AttentionSignalOut(**s.to_dict()) for s in alloc.suppressed_signals
        ],
        attention_threshold=alloc.attention_threshold,
        cognitive_load=alloc.cognitive_load,
        top_signal_id=alloc.top_signal_id,
        top_signal_type=alloc.top_signal_type,
        noise_ratio=alloc.noise_ratio,
        explanation=alloc.explanation,
    )


def _emergent_to_out(ec: emergent_coordination.EmergentCoordination) -> EmergentCoordinationOut:
    def _pat(p: emergent_coordination.EmergentPattern) -> EmergentPatternOut:
        return EmergentPatternOut(**p.to_dict())

    return EmergentCoordinationOut(
        channel_id=ec.channel_id,
        platform=ec.platform,
        patterns=[_pat(p) for p in ec.patterns],
        synergies=[_pat(p) for p in ec.synergies],
        conflicts=[_pat(p) for p in ec.conflicts],
        top_pattern_id=ec.top_pattern_id,
        overall_coherence=ec.overall_coherence,
        opportunity_score=ec.opportunity_score,
        explanation=ec.explanation,
    )


def _meta_consensus_to_out(mc: meta_consensus.MetaConsensus) -> MetaConsensusOut:
    from app.schemas.cognitive.responses import ConsensusInputOut, ConflictResolutionOut
    return MetaConsensusOut(
        channel_id=mc.channel_id,
        platform=mc.platform,
        inputs=[ConsensusInputOut(**i.to_dict()) for i in mc.inputs],
        directive=mc.directive,
        urgency=mc.urgency,
        confidence=mc.confidence,
        conflicts=[ConflictResolutionOut(**c.to_dict()) for c in mc.conflicts],
        conflict_count=mc.conflict_count,
        dominant_source=mc.dominant_source,
        adaptive_weights=mc.adaptive_weights,
        uncertainty_flag=mc.uncertainty_flag,
        explanation=mc.explanation,
    )


def _workflow_to_out(plan: self_organizing_workflows.ReorganizationPlan) -> ReorganizationPlanOut:
    from app.schemas.cognitive.responses import WorkflowMutationOut
    return ReorganizationPlanOut(
        plan_id=plan.plan_id,
        channel_id=plan.channel_id,
        original_workflow=plan.original_workflow,
        proposed_workflow=plan.proposed_workflow,
        mutations=[WorkflowMutationOut(**m.to_dict()) for m in plan.mutations],
        applied_mutations=plan.applied_mutations,
        suppressed_mutations=plan.suppressed_mutations,
        total_improvement_pct=plan.total_improvement_pct,
        is_stable=plan.is_stable,
        rollback_available=plan.rollback_available,
        explanation=plan.explanation,
    )


def _snapshot_to_out(snap: live_state.CognitiveSnapshot) -> CognitiveSnapshotOut:
    return CognitiveSnapshotOut(**snap.to_dict())


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("/state", response_model=CognitiveSnapshotOut)
async def get_live_state():
    """Return the current live cognitive state snapshot."""
    snap = live_state.current()
    return _snapshot_to_out(snap)


@router.get("/attention", response_model=AttentionAllocationOut)
async def get_attention_allocation(
    channel_id: str = Query(...),
    platform: str = Query(...),
    cognitive_load: float = Query(0.0, ge=0.0, le=1.0),
    db: AsyncSession = Depends(get_db),
):
    """Compute and return the current attention allocation for a channel."""
    signals = _default_signals()
    alloc = attention_allocator.allocate(
        channel_id=channel_id,
        platform=platform,
        signals=signals,
        cognitive_load=cognitive_load,
    )

    rec = AttentionAllocationRecord(
        channel_id=channel_id,
        platform=platform,
        focused_signals=[s.to_dict() for s in alloc.focused_signals],
        suppressed_signals=[s.to_dict() for s in alloc.suppressed_signals],
        attention_threshold=alloc.attention_threshold,
        cognitive_load=alloc.cognitive_load,
        top_signal_id=alloc.top_signal_id,
        top_signal_type=alloc.top_signal_type,
        noise_ratio=alloc.noise_ratio,
        explanation=alloc.explanation,
        raw_payload=alloc.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_state.apply("attention_allocator", {
        "cognitive_load":   alloc.cognitive_load,
        "top_signal_id":    alloc.top_signal_id,
        "top_signal_type":  alloc.top_signal_type,
        "noise_ratio":      alloc.noise_ratio,
    })

    return _attention_to_out(alloc)


@router.get("/routes", response_model=RoutingPlanOut)
async def get_agent_routes(
    channel_id: str = Query(...),
    platform: str = Query(...),
    urgency: str = Query("low"),
    db: AsyncSession = Depends(get_db),
):
    """Compute and return the current agent routing plan for a channel."""
    ctx = _default_context(channel_id, platform)
    ctx["urgency"] = urgency

    all_agents = list(agent_router._AGENT_CAPABILITIES.keys())
    plan = agent_router.route(
        channel_id=channel_id,
        platform=platform,
        requested_agents=all_agents,
        context=ctx,
    )

    rec = AgentRouteRecord(
        route_id=plan.route_id,
        channel_id=channel_id,
        platform=platform,
        routes=[r.to_dict() for r in plan.routes],
        active_agents=plan.active_agents,
        deduped_agents=plan.deduped_agents,
        skipped_agents=plan.skipped_agents,
        parallel_groups=plan.parallel_groups,
        overall_confidence=plan.overall_confidence,
        urgency_mode=plan.urgency_mode,
        explanation=plan.explanation,
        raw_payload=plan.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_state.apply("agent_router", {
        "active_agents": plan.active_agents,
        "urgency_mode":  plan.urgency_mode,
    })

    return _routing_to_out(plan)


@router.get("/emergent-patterns", response_model=EmergentCoordinationOut)
async def get_emergent_patterns(
    channel_id: str = Query(...),
    platform: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """Detect and return emergent cross-system coordination patterns."""
    ctx = _default_context(channel_id, platform)
    ec = emergent_coordination.detect(
        channel_id=channel_id,
        platform=platform,
        context=ctx,
    )

    rec = EmergentPatternRecord(
        channel_id=channel_id,
        platform=platform,
        patterns=[p.to_dict() for p in ec.patterns],
        synergy_count=len(ec.synergies),
        conflict_count=len(ec.conflicts),
        top_pattern_id=ec.top_pattern_id,
        overall_coherence=ec.overall_coherence,
        opportunity_score=ec.opportunity_score,
        explanation=ec.explanation,
        raw_payload=ec.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_state.apply("emergent_coordination", {
        "emergent_pattern_count": len(ec.patterns),
        "synergy_count":          len(ec.synergies),
        "conflict_count":         len(ec.conflicts),
        "top_pattern_id":         ec.top_pattern_id,
    })

    return _emergent_to_out(ec)


@router.get("/meta-consensus", response_model=MetaConsensusOut)
async def get_meta_consensus(
    channel_id: str = Query(...),
    platform: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """Resolve and return the meta-consensus directive across all intelligence layers."""
    consensus_inputs = [
        {"source": "realtime",    "urgency": "low",  "confidence": 0.70,
         "direction": "maintain", "health_score": 1.0, "key_signal": "stable metrics"},
        {"source": "predictive",  "urgency": "low",  "confidence": 0.65,
         "direction": "maintain", "health_score": 1.0, "key_signal": "steady forecast"},
        {"source": "strategy",    "urgency": "low",  "confidence": 0.60,
         "direction": "optimize", "health_score": 1.0, "key_signal": "growth opportunity"},
        {"source": "operations",  "urgency": "low",  "confidence": 0.75,
         "direction": "maintain", "health_score": 1.0, "key_signal": "queue healthy"},
    ]

    mc = meta_consensus.resolve(
        channel_id=channel_id,
        platform=platform,
        consensus_inputs=consensus_inputs,
    )

    rec = MetaConsensusRecord(
        channel_id=channel_id,
        platform=platform,
        directive=mc.directive,
        urgency=mc.urgency,
        confidence=mc.confidence,
        conflict_count=mc.conflict_count,
        dominant_source=mc.dominant_source,
        uncertainty_flag=mc.uncertainty_flag,
        inputs=[i.to_dict() for i in mc.inputs],
        conflicts=[c.to_dict() for c in mc.conflicts],
        adaptive_weights=mc.adaptive_weights,
        explanation=mc.explanation,
        raw_payload=mc.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_state.apply("meta_consensus", {
        "directive":       mc.directive,
        "overall_urgency": mc.urgency,
        "meta_confidence": mc.confidence,
        "uncertainty_flag": mc.uncertainty_flag,
    })

    return _meta_consensus_to_out(mc)


@router.get("/orchestration", response_model=OrchestrationPlanOut)
async def get_orchestration(
    channel_id: str = Query(...),
    platform: str = Query(...),
    recursion_depth: int = Query(0, ge=0, le=3),
    db: AsyncSession = Depends(get_db),
):
    """Generate and return a cognitive orchestration plan for a channel."""
    ctx = _default_context(channel_id, platform)
    plan = cognitive_orchestrator.orchestrate(
        channel_id=channel_id,
        platform=platform,
        context=ctx,
        recursion_depth=recursion_depth,
    )

    rec = OrchestrationDecision(
        plan_id=plan.plan_id,
        channel_id=channel_id,
        platform=platform,
        activations=[a.to_dict() for a in plan.activations],
        active_layers=plan.active_layers,
        skipped_layers=plan.skipped_layers,
        orchestration_mode=plan.orchestration_mode,
        recursion_depth=plan.recursion_depth,
        has_conflicts=bool(plan.safety_gates_triggered),
        safety_gates_triggered=plan.safety_gates_triggered,
        estimated_total_ms=plan.estimated_total_ms,
        confidence=plan.confidence,
        explanation=plan.explanation,
        raw_payload=plan.to_dict(),
    )
    db.add(rec)
    await db.commit()

    await live_state.apply("cognitive_orchestrator", {
        "active_layers":      plan.active_layers,
        "orchestration_mode": plan.orchestration_mode,
        "recursion_depth":    plan.recursion_depth,
        "overload_detected":  plan.overload_detected,
        "safety_gates":       plan.safety_gates_triggered,
    })

    return _orchestration_to_out(plan)


@router.post("/rebalance", response_model=LiveCoordinationOut)
async def rebalance(
    req: RebalanceRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Full cognitive rebalance — runs all coordination engines and returns
    a composite live coordination snapshot.
    """
    channel_id = req.channel_id
    platform   = req.platform
    ctx        = req.context or _default_context(channel_id, platform)
    signals    = req.signals or _default_signals()
    consensus_inputs = req.consensus_inputs or [
        {"source": "realtime",   "urgency": "low",  "confidence": 0.70,
         "direction": "maintain", "health_score": 1.0, "key_signal": "stable"},
        {"source": "operations", "urgency": "low",  "confidence": 0.75,
         "direction": "maintain", "health_score": 1.0, "key_signal": "queue healthy"},
    ]
    workflow        = req.workflow or ["analytics_collection", "intelligence_analysis",
                                       "recommendation_generation", "optimization_loop"]
    requested_agents = req.requested_agents or list(agent_router._AGENT_CAPABILITIES.keys())

    # Run all engines
    orch  = cognitive_orchestrator.orchestrate(channel_id, platform, ctx, req.recursion_depth)
    route = agent_router.route(channel_id, platform, requested_agents, ctx)
    alloc = attention_allocator.allocate(channel_id, platform, signals,
                                         ctx.get("cognitive_load", 0.0), ctx)
    ec    = emergent_coordination.detect(channel_id, platform, ctx)
    mc    = meta_consensus.resolve(channel_id, platform, consensus_inputs)
    wf    = self_organizing_workflows.reorganize(channel_id, workflow, ctx)

    # Persist session record
    session_rec = CognitiveSession(
        session_id=orch.plan_id,
        channel_id=channel_id,
        platform=platform,
        orchestration_mode=orch.orchestration_mode,
        active_layers=orch.active_layers,
        recursion_depth=orch.recursion_depth,
        overload_detected=orch.overload_detected,
        safety_gates=orch.safety_gates_triggered,
        directive=mc.directive,
        overall_urgency=mc.urgency,
        meta_confidence=mc.confidence,
        explanation=orch.explanation,
        raw_payload={
            "orchestration": orch.to_dict(),
            "routing":       route.to_dict(),
            "attention":     alloc.to_dict(),
            "emergent":      ec.to_dict(),
            "meta_consensus": mc.to_dict(),
            "workflow":      wf.to_dict(),
        },
    )
    db.add(session_rec)
    await db.commit()

    # Update live state
    await live_state.apply("rebalance", {
        "active_layers":          orch.active_layers,
        "orchestration_mode":     orch.orchestration_mode,
        "recursion_depth":        orch.recursion_depth,
        "overload_detected":      orch.overload_detected,
        "safety_gates":           orch.safety_gates_triggered,
        "active_agents":          route.active_agents,
        "urgency_mode":           route.urgency_mode,
        "cognitive_load":         alloc.cognitive_load,
        "is_overloaded":          orch.overload_detected,
        "top_signal_id":          alloc.top_signal_id,
        "top_signal_type":        alloc.top_signal_type,
        "noise_ratio":            alloc.noise_ratio,
        "emergent_pattern_count": len(ec.patterns),
        "synergy_count":          len(ec.synergies),
        "conflict_count":         len(ec.conflicts),
        "top_pattern_id":         ec.top_pattern_id,
        "directive":              mc.directive,
        "overall_urgency":        mc.urgency,
        "meta_confidence":        mc.confidence,
        "workflow_is_stable":     wf.is_stable,
        "pending_mutations":      wf.applied_mutations,
        "uncertainty_flag":       mc.uncertainty_flag,
    })

    snap = live_state.current()

    return LiveCoordinationOut(
        channel_id=channel_id,
        platform=platform,
        orchestration=_orchestration_to_out(orch),
        routing=_routing_to_out(route),
        attention=_attention_to_out(alloc),
        emergent=_emergent_to_out(ec),
        meta_consensus=_meta_consensus_to_out(mc),
        workflow=_workflow_to_out(wf),
        live_state=_snapshot_to_out(snap),
        generated_at=_now(),
    )


@router.get("/live-coordination", response_model=LiveCoordinationOut)
async def get_live_coordination(
    channel_id: str = Query(...),
    platform: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Return a full live coordination snapshot without triggering a rebalance.
    Runs all engines with default context for a read-only coordination view.
    """
    ctx     = _default_context(channel_id, platform)
    signals = _default_signals()

    orch  = cognitive_orchestrator.orchestrate(channel_id, platform, ctx)
    route = agent_router.route(channel_id, platform,
                               list(agent_router._AGENT_CAPABILITIES.keys()), ctx)
    alloc = attention_allocator.allocate(channel_id, platform, signals, 0.0, ctx)
    ec    = emergent_coordination.detect(channel_id, platform, ctx)
    mc    = meta_consensus.resolve(channel_id, platform, [
        {"source": "realtime",   "urgency": "low",  "confidence": 0.70,
         "direction": "maintain", "health_score": 1.0, "key_signal": "stable"},
        {"source": "operations", "urgency": "low",  "confidence": 0.75,
         "direction": "maintain", "health_score": 1.0, "key_signal": "queue healthy"},
    ])
    wf = self_organizing_workflows.reorganize(channel_id, [
        "analytics_collection", "intelligence_analysis",
        "recommendation_generation", "optimization_loop",
    ], ctx)

    snap = live_state.current()

    return LiveCoordinationOut(
        channel_id=channel_id,
        platform=platform,
        orchestration=_orchestration_to_out(orch),
        routing=_routing_to_out(route),
        attention=_attention_to_out(alloc),
        emergent=_emergent_to_out(ec),
        meta_consensus=_meta_consensus_to_out(mc),
        workflow=_workflow_to_out(wf),
        live_state=_snapshot_to_out(snap),
        generated_at=_now(),
    )
