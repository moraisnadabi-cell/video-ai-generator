"""Routes — Phase 20 Autonomous Enterprise Coordination Layer."""
from __future__ import annotations
import time

from fastapi import APIRouter, HTTPException
from sqlalchemy import select, desc

from app.database import get_session
from app.models.enterprise.enterprise_models import (
    OrchestrationPlanRecord,
    GovernanceFrameworkRecord,
    ExecutiveDecisionRecord,
    OrgIntelligenceRecord,
    StrategyNetworkRecord,
    BalancingReportRecord,
)
from app.schemas.enterprise.responses import (
    OrchestrationPlanSchema,
    GovernanceFrameworkSchema,
    DecisionSimulationSchema,
    OrgIntelligenceSchema,
    StrategyNetworkSchema,
    BalancingReportSchema,
    EnterpriseHistorySchema,
)
from app.services.enterprise.cross_company_orchestrator import orchestrate
from app.services.enterprise.cognitive_governance_engine import govern
from app.services.enterprise.executive_decision_simulator import simulate_decision
from app.services.enterprise.organizational_intelligence import analyze_org
from app.services.enterprise.operational_strategy_network import map_strategy_network
from app.services.enterprise.self_balancing_infrastructure import assess_balance

router = APIRouter(prefix="/enterprise", tags=["enterprise"])

_COOLDOWN = 8.0
_last: dict[str, float] = {}


def _check_cooldown(key: str) -> None:
    now = time.time()
    if now - _last.get(key, 0) < _COOLDOWN:
        raise HTTPException(429, f"Cooldown active for {key}. Retry in a few seconds.")
    _last[key] = now


# ── 1. Cross-Company Orchestration ───────────────────────────────────────────

@router.post("/orchestration", response_model=OrchestrationPlanSchema)
async def cross_company_orchestration(body: dict):
    """Design cross-entity orchestration plan for a multi-company ecosystem."""
    _check_cooldown("orchestration")
    ecosystem_name = str(body.get("ecosystem_name", "Enterprise Ecosystem"))
    company_count  = int(body.get("company_count", 4))
    context        = dict(body.get("context", {}))

    result = await orchestrate(ecosystem_name, company_count, context)

    async with get_session() as session:
        rec = OrchestrationPlanRecord(
            plan_id=result.plan_id,
            ecosystem_name=result.ecosystem_name,
            company_nodes=[n.__dict__ for n in result.company_nodes],
            coordination_topology=result.coordination_topology,
            shared_initiatives=result.shared_initiatives,
            resource_allocation=result.resource_allocation,
            dependency_resolution_order=result.dependency_resolution_order,
            bottleneck_nodes=result.bottleneck_nodes,
            value_flow_efficiency=result.value_flow_efficiency,
            orchestration_risk=result.orchestration_risk,
            recommendations=result.recommendations,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return OrchestrationPlanSchema(**result.to_dict())


# ── 2. Cognitive Governance ───────────────────────────────────────────────────

@router.post("/governance", response_model=GovernanceFrameworkSchema)
async def cognitive_governance(body: dict):
    """Define enterprise-scale AI governance framework with policies and audit trails."""
    _check_cooldown("governance")
    organization = str(body.get("organization", "Enterprise Corp"))
    context      = dict(body.get("context", {}))

    result = await govern(organization, context)

    async with get_session() as session:
        rec = GovernanceFrameworkRecord(
            framework_id=result.framework_id,
            organization=result.organization,
            policies=[p.__dict__ for p in result.policies],
            overall_compliance_score=result.overall_compliance_score,
            governance_maturity=result.governance_maturity,
            risk_exposure=result.risk_exposure,
            autonomous_decision_coverage=result.autonomous_decision_coverage,
            human_oversight_requirements=result.human_oversight_requirements,
            audit_trail_completeness=result.audit_trail_completeness,
            improvement_priorities=result.improvement_priorities,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return GovernanceFrameworkSchema(**result.to_dict())


# ── 3. Executive Decision Simulation ─────────────────────────────────────────

@router.post("/executive-decision", response_model=DecisionSimulationSchema)
async def executive_decision(body: dict):
    """Simulate distributed executive team decision dynamics for a strategic topic."""
    _check_cooldown("execdecision")
    decision_topic = str(body.get("decision_topic", "Market expansion strategy"))
    decision_type  = str(body.get("decision_type", "strategic"))
    context        = dict(body.get("context", {}))

    valid_types = {"strategic", "operational", "investment", "crisis"}
    if decision_type not in valid_types:
        decision_type = "strategic"

    result = await simulate_decision(decision_topic, decision_type, context)

    async with get_session() as session:
        rec = ExecutiveDecisionRecord(
            simulation_id=result.simulation_id,
            decision_topic=result.decision_topic,
            decision_type=result.decision_type,
            executive_voices=[v.__dict__ for v in result.executive_voices],
            consensus_score=result.consensus_score,
            groupthink_risk=result.groupthink_risk,
            decision_velocity_days=result.decision_velocity_days,
            recommended_decision=result.recommended_decision,
            dissenting_perspectives=result.dissenting_perspectives,
            key_blind_spots=result.key_blind_spots,
            optimal_decision_process=result.optimal_decision_process,
            expected_outcome_quality=result.expected_outcome_quality,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return DecisionSimulationSchema(**result.to_dict())


# ── 4. Organizational Intelligence ────────────────────────────────────────────

@router.post("/org-intelligence", response_model=OrgIntelligenceSchema)
async def org_intelligence(body: dict):
    """Analyze adaptive organizational health, silos, bottlenecks, and learning velocity."""
    _check_cooldown("orgintel")
    organization = str(body.get("organization", "Enterprise Corp"))
    context      = dict(body.get("context", {}))

    result = await analyze_org(organization, context)

    async with get_session() as session:
        rec = OrgIntelligenceRecord(
            report_id=result.report_id,
            organization=result.organization,
            team_units=[t.__dict__ for t in result.team_units],
            org_health_score=result.org_health_score,
            adaptability_index=result.adaptability_index,
            knowledge_silo_risk=result.knowledge_silo_risk,
            collaboration_efficiency=result.collaboration_efficiency,
            structural_bottlenecks=result.structural_bottlenecks,
            design_recommendations=result.design_recommendations,
            learning_velocity=result.learning_velocity,
            change_readiness=result.change_readiness,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return OrgIntelligenceSchema(**result.to_dict())


# ── 5. Operational Strategy Network ──────────────────────────────────────────

@router.post("/strategy-network", response_model=StrategyNetworkSchema)
async def strategy_network(body: dict):
    """Map large-scale initiative portfolio, resource contention, and OKR cascade."""
    _check_cooldown("strategynet")
    organization = str(body.get("organization", "Enterprise Corp"))
    context      = dict(body.get("context", {}))

    result = await map_strategy_network(organization, context)

    async with get_session() as session:
        rec = StrategyNetworkRecord(
            network_id=result.network_id,
            organization=result.organization,
            initiatives=[i.__dict__ for i in result.initiatives],
            portfolio_health=result.portfolio_health,
            resource_contention_score=result.resource_contention_score,
            strategic_alignment_score=result.strategic_alignment_score,
            okr_cascade_efficiency=result.okr_cascade_efficiency,
            critical_path=result.critical_path,
            contention_resolution=result.contention_resolution,
            priority_conflicts=result.priority_conflicts,
            recommended_portfolio_actions=result.recommended_portfolio_actions,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return StrategyNetworkSchema(**result.to_dict())


# ── 6. Self-Balancing Infrastructure ─────────────────────────────────────────

@router.post("/infrastructure-balance", response_model=BalancingReportSchema)
async def infrastructure_balance(body: dict):
    """Assess self-balancing status of enterprise cognitive infrastructure."""
    _check_cooldown("infrabalance")
    infrastructure_name = str(body.get("infrastructure_name", "Enterprise Cognitive Infrastructure"))
    context             = dict(body.get("context", {}))

    result = await assess_balance(infrastructure_name, context)

    async with get_session() as session:
        rec = BalancingReportRecord(
            report_id=result.report_id,
            infrastructure_name=result.infrastructure_name,
            nodes=[n.__dict__ for n in result.nodes],
            overall_health=result.overall_health,
            load_variance=result.load_variance,
            rebalance_recommended=result.rebalance_recommended,
            rebalance_urgency=result.rebalance_urgency,
            overloaded_nodes=result.overloaded_nodes,
            underutilized_nodes=result.underutilized_nodes,
            auto_scaling_actions=result.auto_scaling_actions,
            resilience_score=result.resilience_score,
            single_points_of_failure=result.single_points_of_failure,
            recommendations=result.recommendations,
            confidence=result.confidence,
            source=result.source,
        )
        session.add(rec)
        await session.commit()

    return BalancingReportSchema(**result.to_dict())


# ── 7. History ────────────────────────────────────────────────────────────────

@router.get("/history", response_model=EnterpriseHistorySchema)
async def enterprise_history(limit: int = 10):
    """Return recent records from all Phase 20 enterprise coordination engines."""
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

        orch  = await _fetch(OrchestrationPlanRecord, limit)
        gov   = await _fetch(GovernanceFrameworkRecord, limit)
        dec   = await _fetch(ExecutiveDecisionRecord, limit)
        org   = await _fetch(OrgIntelligenceRecord, limit)
        strat = await _fetch(StrategyNetworkRecord, limit)
        bal   = await _fetch(BalancingReportRecord, limit)

    total = sum(len(x) for x in [orch, gov, dec, org, strat, bal])
    return EnterpriseHistorySchema(
        orchestration_plans=orch,
        governance_frameworks=gov,
        executive_decisions=dec,
        org_intelligence_reports=org,
        strategy_networks=strat,
        balancing_reports=bal,
        total_records=total,
    )
