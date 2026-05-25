"""DB models — Phase 20 Autonomous Enterprise Coordination Layer."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, JSON, DateTime, Text

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class OrchestrationPlanRecord(Base):
    __tablename__ = "ent_orchestration_plans"
    id                          = Column(Integer, primary_key=True, autoincrement=True)
    plan_id                     = Column(String(64), unique=True, index=True)
    ecosystem_name              = Column(String(255), index=True)
    company_nodes               = Column(JSON)
    coordination_topology       = Column(String(32))
    shared_initiatives          = Column(JSON)
    resource_allocation         = Column(JSON)
    dependency_resolution_order = Column(JSON)
    bottleneck_nodes            = Column(JSON)
    value_flow_efficiency       = Column(Float)
    orchestration_risk          = Column(Float)
    recommendations             = Column(JSON)
    confidence                  = Column(Float)
    source                      = Column(String(32))
    created_at                  = Column(DateTime(timezone=True), default=_now, index=True)


class GovernanceFrameworkRecord(Base):
    __tablename__ = "ent_governance_frameworks"
    id                            = Column(Integer, primary_key=True, autoincrement=True)
    framework_id                  = Column(String(64), unique=True, index=True)
    organization                  = Column(String(255), index=True)
    policies                      = Column(JSON)
    overall_compliance_score      = Column(Float)
    governance_maturity           = Column(String(32))
    risk_exposure                 = Column(Float)
    autonomous_decision_coverage  = Column(Float)
    human_oversight_requirements  = Column(JSON)
    audit_trail_completeness      = Column(Float)
    improvement_priorities        = Column(JSON)
    confidence                    = Column(Float)
    source                        = Column(String(32))
    created_at                    = Column(DateTime(timezone=True), default=_now, index=True)


class ExecutiveDecisionRecord(Base):
    __tablename__ = "ent_executive_decisions"
    id                       = Column(Integer, primary_key=True, autoincrement=True)
    simulation_id            = Column(String(64), unique=True, index=True)
    decision_topic           = Column(String(255), index=True)
    decision_type            = Column(String(64))
    executive_voices         = Column(JSON)
    consensus_score          = Column(Float)
    groupthink_risk          = Column(Float)
    decision_velocity_days   = Column(Integer)
    recommended_decision     = Column(Text)
    dissenting_perspectives  = Column(JSON)
    key_blind_spots          = Column(JSON)
    optimal_decision_process = Column(Text)
    expected_outcome_quality = Column(Float)
    confidence               = Column(Float)
    source                   = Column(String(32))
    created_at               = Column(DateTime(timezone=True), default=_now, index=True)


class OrgIntelligenceRecord(Base):
    __tablename__ = "ent_org_intelligence"
    id                       = Column(Integer, primary_key=True, autoincrement=True)
    report_id                = Column(String(64), unique=True, index=True)
    organization             = Column(String(255), index=True)
    team_units               = Column(JSON)
    org_health_score         = Column(Float)
    adaptability_index       = Column(Float)
    knowledge_silo_risk      = Column(Float)
    collaboration_efficiency = Column(Float)
    structural_bottlenecks   = Column(JSON)
    design_recommendations   = Column(JSON)
    learning_velocity        = Column(String(32))
    change_readiness         = Column(Float)
    confidence               = Column(Float)
    source                   = Column(String(32))
    created_at               = Column(DateTime(timezone=True), default=_now, index=True)


class StrategyNetworkRecord(Base):
    __tablename__ = "ent_strategy_networks"
    id                            = Column(Integer, primary_key=True, autoincrement=True)
    network_id                    = Column(String(64), unique=True, index=True)
    organization                  = Column(String(255), index=True)
    initiatives                   = Column(JSON)
    portfolio_health              = Column(Float)
    resource_contention_score     = Column(Float)
    strategic_alignment_score     = Column(Float)
    okr_cascade_efficiency        = Column(Float)
    critical_path                 = Column(JSON)
    contention_resolution         = Column(JSON)
    priority_conflicts            = Column(JSON)
    recommended_portfolio_actions = Column(JSON)
    confidence                    = Column(Float)
    source                        = Column(String(32))
    created_at                    = Column(DateTime(timezone=True), default=_now, index=True)


class BalancingReportRecord(Base):
    __tablename__ = "ent_balancing_reports"
    id                        = Column(Integer, primary_key=True, autoincrement=True)
    report_id                 = Column(String(64), unique=True, index=True)
    infrastructure_name       = Column(String(255), index=True)
    nodes                     = Column(JSON)
    overall_health            = Column(Float)
    load_variance             = Column(Float)
    rebalance_recommended     = Column(Boolean)
    rebalance_urgency         = Column(String(32))
    overloaded_nodes          = Column(JSON)
    underutilized_nodes       = Column(JSON)
    auto_scaling_actions      = Column(JSON)
    resilience_score          = Column(Float)
    single_points_of_failure  = Column(JSON)
    recommendations           = Column(JSON)
    confidence                = Column(Float)
    source                    = Column(String(32))
    created_at                = Column(DateTime(timezone=True), default=_now, index=True)
