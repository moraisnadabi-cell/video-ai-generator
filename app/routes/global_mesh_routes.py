"""Routes — Phase 21 Global Cognitive Mesh Infrastructure."""
from __future__ import annotations
import time

from fastapi import APIRouter, HTTPException
from sqlalchemy import select, desc

from app.database import get_session
from app.models.global_mesh.global_mesh_models import (
    MeshTopologyRecord,
    GlobalCognitionRecord,
    RegionalAdaptationRecord,
    FederationStateRecord,
    OrchestrationStateRecord,
    ResilienceReportRecord,
)
from app.schemas.global_mesh.responses import (
    MeshTopologySchema,
    GlobalCognitionSchema,
    RegionalAdaptationSchema,
    FederationStateSchema,
    OrchestrationStateSchema,
    ResilienceReportSchema,
    GlobalMeshHistorySchema,
)
from app.services.global_mesh.multi_region_mesh import build_mesh
from app.services.global_mesh.global_cognition_engine import synthesize
from app.services.global_mesh.regional_adaptation import adapt_for_region
from app.services.global_mesh.cluster_federation import federate
from app.services.global_mesh.distributed_orchestration import orchestrate_global
from app.services.global_mesh.resilience_coordinator import coordinate_resilience

router = APIRouter(prefix="/global-mesh", tags=["global-mesh"])

_COOLDOWN = 8.0
_last: dict[str, float] = {}

_VALID_REGIONS = {
    "north_america", "europe", "latin_america", "southeast_asia", "east_asia",
}


def _check_cooldown(key: str) -> None:
    now = time.time()
    if now - _last.get(key, 0) < _COOLDOWN:
        raise HTTPException(429, f"Cooldown active for {key}. Retry in a few seconds.")
    _last[key] = now


# ── 1. Multi-Region Intelligence Mesh ────────────────────────────────────────

@router.post("/mesh-topology", response_model=MeshTopologySchema)
async def mesh_topology(body: dict):
    """Build and assess multi-region intelligence mesh topology."""
    _check_cooldown("meshtopology")
    mesh_name       = str(body.get("mesh_name", "Global Intelligence Mesh"))
    active_regions  = list(body.get("active_regions", []))
    context         = dict(body.get("context", {}))

    result = await build_mesh(mesh_name, active_regions or None, context)

    async with get_session() as session:
        rec = MeshTopologyRecord(
            topology_id=result.topology_id,
            mesh_name=result.mesh_name,
            region_nodes=[n.__dict__ for n in result.region_nodes],
            total_regions=result.total_regions,
            average_inter_region_latency_ms=result.average_inter_region_latency_ms,
            mesh_coverage_pct=result.mesh_coverage_pct,
            routing_strategy=result.routing_strategy,
            hot_spots=result.hot_spots,
            cold_regions=result.cold_regions,
            recommended_expansions=result.recommended_expansions,
            global_intelligence_score=result.global_intelligence_score,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return MeshTopologySchema(**result.to_dict())


# ── 2. Global Distributed Cognition ──────────────────────────────────────────

@router.post("/global-cognition", response_model=GlobalCognitionSchema)
async def global_cognition(body: dict):
    """Synthesize global distributed cognition state across all regions."""
    _check_cooldown("globalcognition")
    domain  = str(body.get("domain", "content intelligence"))
    context = dict(body.get("context", {}))

    result = await synthesize(domain, context)

    async with get_session() as session:
        rec = GlobalCognitionRecord(
            state_id=result.state_id,
            domain=domain,
            timestamp_utc=result.timestamp_utc,
            active_signals=[s.__dict__ for s in result.active_signals],
            global_insight_synthesis=result.global_insight_synthesis,
            emergent_patterns=result.emergent_patterns,
            cognitive_load_distribution=result.cognitive_load_distribution,
            knowledge_convergence_score=result.knowledge_convergence_score,
            consensus_intelligence_level=result.consensus_intelligence_level,
            divergence_alerts=result.divergence_alerts,
            top_global_opportunities=result.top_global_opportunities,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return GlobalCognitionSchema(**result.to_dict())


# ── 3. Regional Adaptation ────────────────────────────────────────────────────

@router.post("/regional-adaptation", response_model=RegionalAdaptationSchema)
async def regional_adaptation(body: dict):
    """Generate region-specific content and cultural adaptation strategy."""
    _check_cooldown("regionaladapt")
    region        = str(body.get("region", "north_america"))
    content_topic = str(body.get("content_topic", "content creation tips"))
    context       = dict(body.get("context", {}))

    if region not in _VALID_REGIONS:
        raise HTTPException(422, f"region must be one of: {sorted(_VALID_REGIONS)}")

    result = await adapt_for_region(region, content_topic, context)

    async with get_session() as session:
        rec = RegionalAdaptationRecord(
            adaptation_id=result.adaptation_id,
            region=result.region,
            content_topic=result.content_topic,
            localization_score=result.localization_score,
            platform_priority_order=result.platform_priority_order,
            language_strategy=result.language_strategy,
            cultural_dos=result.cultural_dos,
            cultural_donts=result.cultural_donts,
            tone_adjustment=result.tone_adjustment,
            format_recommendations=result.format_recommendations,
            regulatory_notes=result.regulatory_notes,
            estimated_reach_multiplier=result.estimated_reach_multiplier,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return RegionalAdaptationSchema(**result.to_dict())


# ── 4. Cross-Cluster Intelligence Federation ──────────────────────────────────

@router.post("/cluster-federation", response_model=FederationStateSchema)
async def cluster_federation(body: dict):
    """Federate intelligence across independent cognitive clusters globally."""
    _check_cooldown("clusterfed")
    federation_name = str(body.get("federation_name", "Global Intelligence Federation"))
    cluster_count   = int(body.get("cluster_count", 6))
    context         = dict(body.get("context", {}))

    result = await federate(federation_name, cluster_count, context)

    async with get_session() as session:
        rec = FederationStateRecord(
            federation_id=result.federation_id,
            federation_name=result.federation_name,
            clusters=[c.__dict__ for c in result.clusters],
            federated_intelligence_score=result.federated_intelligence_score,
            consensus_reach_time_ms=result.consensus_reach_time_ms,
            privacy_preservation_level=result.privacy_preservation_level,
            trust_network_health=result.trust_network_health,
            outlier_clusters=result.outlier_clusters,
            federated_insights=result.federated_insights,
            synchronization_efficiency=result.synchronization_efficiency,
            conflict_resolution_policy=result.conflict_resolution_policy,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return FederationStateSchema(**result.to_dict())


# ── 5. Massively Distributed Orchestration ────────────────────────────────────

@router.post("/distributed-orchestration", response_model=OrchestrationStateSchema)
async def distributed_orchestration(body: dict):
    """Orchestrate cognitive workloads at planetary scale with SLA management."""
    _check_cooldown("distorch")
    workload_name = str(body.get("workload_name", "Global Cognitive Workload"))
    context       = dict(body.get("context", {}))

    result = await orchestrate_global(workload_name, context)

    async with get_session() as session:
        rec = OrchestrationStateRecord(
            orchestration_id=result.orchestration_id,
            workload_name=workload_name,
            global_throughput_rps=result.global_throughput_rps,
            active_tasks=[t.__dict__ for t in result.active_tasks],
            region_utilization=result.region_utilization,
            sla_compliance_rate=result.sla_compliance_rate,
            failed_tasks_rate=result.failed_tasks_rate,
            average_latency_ms=result.average_latency_ms,
            peak_load_region=result.peak_load_region,
            failover_events=result.failover_events,
            global_queue_depth=result.global_queue_depth,
            orchestration_efficiency=result.orchestration_efficiency,
            scaling_recommendations=result.scaling_recommendations,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return OrchestrationStateSchema(**result.to_dict())


# ── 6. Global-Scale Resilience Coordination ───────────────────────────────────

@router.post("/resilience", response_model=ResilienceReportSchema)
async def resilience_coordination(body: dict):
    """Assess and coordinate global-scale resilience across the cognitive mesh."""
    _check_cooldown("resilience")
    mesh_name = str(body.get("mesh_name", "Global Cognitive Mesh"))
    context   = dict(body.get("context", {}))

    result = await coordinate_resilience(mesh_name, context)

    async with get_session() as session:
        rec = ResilienceReportRecord(
            report_id=result.report_id,
            mesh_name=result.mesh_name,
            zones=[z.__dict__ for z in result.zones],
            global_resilience_score=result.global_resilience_score,
            cascade_failure_risk=result.cascade_failure_risk,
            mean_time_to_recover_sec=result.mean_time_to_recover_sec,
            mean_time_between_failures_hr=result.mean_time_between_failures_hr,
            single_region_failure_impact=result.single_region_failure_impact,
            multi_region_failure_impact=result.multi_region_failure_impact,
            redundancy_gaps=result.redundancy_gaps,
            chaos_engineering_recommendations=result.chaos_engineering_recommendations,
            recovery_playbooks=result.recovery_playbooks,
            global_sla_achievable=result.global_sla_achievable,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return ResilienceReportSchema(**result.to_dict())


# ── 7. History ────────────────────────────────────────────────────────────────

@router.get("/history", response_model=GlobalMeshHistorySchema)
async def global_mesh_history(limit: int = 10):
    """Return recent records from all Phase 21 global mesh engines."""
    limit = max(1, min(limit, 50))

    async with get_session() as session:
        async def _fetch(model, lim):
            rows = (await session.execute(
                select(model).order_by(desc(model.created_at)).limit(lim)
            )).scalars().all()
            return [
                {c.name: getattr(r, c.name) for c in r.__table__.columns}
                for r in rows
            ]

        meshes    = await _fetch(MeshTopologyRecord, limit)
        cognition = await _fetch(GlobalCognitionRecord, limit)
        adaptations = await _fetch(RegionalAdaptationRecord, limit)
        federations = await _fetch(FederationStateRecord, limit)
        orchs     = await _fetch(OrchestrationStateRecord, limit)
        resilience = await _fetch(ResilienceReportRecord, limit)

    total = sum(len(x) for x in [meshes, cognition, adaptations, federations, orchs, resilience])
    return GlobalMeshHistorySchema(
        mesh_topologies=meshes,
        cognition_states=cognition,
        regional_adaptations=adaptations,
        federation_states=federations,
        orchestration_states=orchs,
        resilience_reports=resilience,
        total_records=total,
    )
