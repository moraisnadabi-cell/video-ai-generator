"""Pydantic schemas — Phase 20 Autonomous Enterprise Coordination Layer."""
from __future__ import annotations
from pydantic import BaseModel, ConfigDict
from typing import Any


class _NsBase(BaseModel):
    model_config = ConfigDict(protected_namespaces=())


# ── Cross-Company Orchestration ───────────────────────────────────────────────

class CompanyNodeSchema(BaseModel):
    node_id: str
    name: str
    role: str
    capability_score: float
    resource_capacity: float
    dependency_count: int
    value_output: float


class OrchestrationPlanSchema(BaseModel):
    plan_id: str
    ecosystem_name: str
    company_nodes: list[CompanyNodeSchema]
    coordination_topology: str
    shared_initiatives: list[str]
    resource_allocation: dict[str, Any]
    dependency_resolution_order: list[str]
    bottleneck_nodes: list[str]
    value_flow_efficiency: float
    orchestration_risk: float
    recommendations: list[str]
    confidence: float
    source: str


# ── Cognitive Governance ──────────────────────────────────────────────────────

class GovernancePolicySchema(BaseModel):
    policy_id: str
    name: str
    domain: str
    authority_level: str
    enforcement: str
    compliance_score: float
    audit_frequency: str
    escalation_path: list[str]


class GovernanceFrameworkSchema(BaseModel):
    framework_id: str
    organization: str
    policies: list[GovernancePolicySchema]
    overall_compliance_score: float
    governance_maturity: str
    risk_exposure: float
    autonomous_decision_coverage: float
    human_oversight_requirements: list[str]
    audit_trail_completeness: float
    improvement_priorities: list[str]
    confidence: float
    source: str


# ── Executive Decision Simulation ─────────────────────────────────────────────

class ExecutiveVoiceSchema(BaseModel):
    voice_id: str
    role: str
    decision_bias: str
    consensus_weight: float
    dissent_probability: float
    key_concern: str


class DecisionSimulationSchema(BaseModel):
    simulation_id: str
    decision_topic: str
    decision_type: str
    executive_voices: list[ExecutiveVoiceSchema]
    consensus_score: float
    groupthink_risk: float
    decision_velocity_days: int
    recommended_decision: str
    dissenting_perspectives: list[str]
    key_blind_spots: list[str]
    optimal_decision_process: str
    expected_outcome_quality: float
    confidence: float
    source: str


# ── Organizational Intelligence ───────────────────────────────────────────────

class TeamUnitSchema(BaseModel):
    unit_id: str
    name: str
    size: int
    domain: str
    collaboration_score: float
    knowledge_flow_rate: float
    autonomy_level: float
    bottleneck_severity: float
    key_strength: str
    key_gap: str


class OrgIntelligenceSchema(_NsBase):
    report_id: str
    organization: str
    team_units: list[TeamUnitSchema]
    org_health_score: float
    adaptability_index: float
    knowledge_silo_risk: float
    collaboration_efficiency: float
    structural_bottlenecks: list[str]
    design_recommendations: list[str]
    learning_velocity: str
    change_readiness: float
    confidence: float
    source: str


# ── Operational Strategy Network ──────────────────────────────────────────────

class StrategicInitiativeSchema(BaseModel):
    initiative_id: str
    name: str
    priority: str
    status: str
    owner_unit: str
    resource_demand: float
    strategic_value: float
    timeline_weeks: int
    dependencies: list[str]
    risk_level: float


class StrategyNetworkSchema(BaseModel):
    network_id: str
    organization: str
    initiatives: list[StrategicInitiativeSchema]
    portfolio_health: float
    resource_contention_score: float
    strategic_alignment_score: float
    okr_cascade_efficiency: float
    critical_path: list[str]
    contention_resolution: list[str]
    priority_conflicts: list[str]
    recommended_portfolio_actions: list[str]
    confidence: float
    source: str


# ── Self-Balancing Infrastructure ─────────────────────────────────────────────

class InfraNodeSchema(BaseModel):
    node_id: str
    name: str
    node_type: str
    current_load: float
    capacity: float
    health_score: float
    auto_scale_enabled: bool
    rebalance_threshold: float
    last_rebalance_ago_min: int


class BalancingReportSchema(BaseModel):
    report_id: str
    infrastructure_name: str
    nodes: list[InfraNodeSchema]
    overall_health: float
    load_variance: float
    rebalance_recommended: bool
    rebalance_urgency: str
    overloaded_nodes: list[str]
    underutilized_nodes: list[str]
    auto_scaling_actions: list[str]
    resilience_score: float
    single_points_of_failure: list[str]
    recommendations: list[str]
    confidence: float
    source: str


# ── History ───────────────────────────────────────────────────────────────────

class EnterpriseHistorySchema(BaseModel):
    orchestration_plans: list[dict]
    governance_frameworks: list[dict]
    executive_decisions: list[dict]
    org_intelligence_reports: list[dict]
    strategy_networks: list[dict]
    balancing_reports: list[dict]
    total_records: int
