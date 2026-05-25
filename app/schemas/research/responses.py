"""Pydantic response schemas for Phase 17 — Recursive Research & Hypothesis Layer."""
from __future__ import annotations
from pydantic import BaseModel
from typing import Any


class GeneratedHypothesisSchema(BaseModel):
    hypothesis_id: str
    parent_id: str | None
    domain: str
    statement: str
    rationale: str
    confidence: float
    strategic_value: float
    novelty: float
    testability: float
    generation: int
    tags: list[str]
    source: str = "template"  # "llm" | "template" | "data_grounded"


class HypothesisTreeSchema(BaseModel):
    root: dict
    depth: int
    children: list[dict]
    total_nodes: int


class RankedHypothesisSchema(BaseModel):
    hypothesis_id: str
    rank: int
    rank_score: float
    confidence: float
    strategic_value: float
    novelty: float
    testability: float


class HypothesisRankingResponse(BaseModel):
    total: int
    ranked: list[RankedHypothesisSchema]


class InferenceSchema(BaseModel):
    inference_id: str
    source_hypothesis_id: str
    inference_type: str
    statement: str
    confidence: float
    actionability: float
    priority: float


class InferenceReportSchema(BaseModel):
    total: int
    top_priority: dict | None
    inferences: list[dict]


class OptimizationOpportunitySchema(BaseModel):
    opportunity_id: str
    hypothesis_id: str
    opportunity_type: str
    description: str
    estimated_impact: float
    effort_estimate: str
    priority_score: float


class DiscoveryResultSchema(BaseModel):
    total: int
    quick_wins: int
    strategic_count: int
    exploratory_count: int
    opportunities: list[dict]


class CampaignPlanSchema(BaseModel):
    campaign_id: str
    hypothesis_id: str
    name: str
    strategy: str
    experiment_slots: list[dict]
    priority: float
    estimated_duration_ms: float
    created_at: str


class ExperimentResultSchema(BaseModel):
    experiment_id: str
    campaign_id: str
    hypothesis_id: str
    worker_id: str
    outcome: str
    confidence: float
    duration_ms: float
    result_data: dict
    rollback_state: dict
    completed_at: str


class AdaptationDecisionSchema(BaseModel):
    action: str
    reason: str
    adjusted_confidence: float
    suggested_variable: dict | None


class RecoveryActionSchema(BaseModel):
    action_id: str
    experiment_id: str
    strategy: str
    steps: list[str]
    estimated_recovery_ms: float
    initiated_at: str


class ResearchGraphSchema(BaseModel):
    graph_id: str
    domain: str
    created_at: str
    node_count: int
    edge_count: int
    nodes: list[dict]
    edges: list[dict]


class GraphObservabilitySchema(BaseModel):
    graph_id: str
    node_count: int
    edge_count: int
    density: float
    avg_node_score: float
    orphan_nodes: int
    max_depth: int
    edge_type_distribution: dict


class KnowledgeMapSummarySchema(BaseModel):
    graph_id: str
    domain_count: int
    total_nodes: int
    total_edges: int
    cross_domain_edges: int


class DiscoverySchema(BaseModel):
    discovery_id: str
    discovery_type: str
    domain: str
    description: str
    impact_score: float
    novelty_score: float
    actionability: float
    evidence: list[dict]
    recommendations: list[str]
    created_at: str


class FrontierReportSchema(BaseModel):
    total_frontier_points: int
    unexplored_count: int
    highest_novelty: float
    frontier_points: list[dict]


class BlindspotReportSchema(BaseModel):
    total: int
    critical_count: int
    blindspots: list[dict]


class ExplorationSessionSchema(BaseModel):
    session_id: str
    domain: str
    total_cycles: int
    converged: bool
    cycles: list[dict]


class NovelStrategySchema(BaseModel):
    strategy_id: str
    domain: str
    title: str
    description: str
    novelty_score: float
    feasibility: float
    source: str


class CausalTestResultSchema(BaseModel):
    test_id: str
    hypothesis_id: str
    cause: str
    effect: str
    test_type: str
    confidence: float
    p_value: float
    effect_size: float
    falsified: bool
    contradictions: list[str]
    variables: dict
    result_data: dict
    created_at: str


class FalsificationAttemptSchema(BaseModel):
    attempt_id: str
    hypothesis_id: str
    strategy: str
    test_result: dict
    falsified: bool
    severity: float
    verdict: str


class ContradictionReportSchema(BaseModel):
    total: int
    critical_count: int
    contradictions: list[dict]


class CausalConfidenceSchema(BaseModel):
    hypothesis_id: str
    combined_confidence: float
    test_count: int
    falsification_rate: float
    evidence_strength: str


class RefinementResultSchema(BaseModel):
    hypothesis_id: str
    cause: str
    effect: str
    final_confidence: float
    cycles_run: int
    converged: bool
    history: list[dict]


class CausalSimReportSchema(BaseModel):
    simulation_id: str
    total_scenarios: int
    high_risk_count: int
    scenarios: list[dict]
    created_at: str


class RecursiveOptimizationSchema(BaseModel):
    session_id: str
    generations_run: int
    final_strategy_score: float
    target_reached: bool
    history: list[dict]
    created_at: str


class EvolutionReportSchema(BaseModel):
    report_id: str
    optimization_result: dict
    methodology_version: dict
    efficiency_score: dict
    next_actions: list[str]
    created_at: str


class EfficiencyScoreSchema(BaseModel):
    hypothesis_efficiency: float
    experiment_efficiency: float
    discovery_efficiency: float
    memory_utilization: float
    composite_score: float
    grade: str


class ResearchTelemetrySchema(BaseModel):
    snapshot_id: str
    memory_state: dict
    failure_state: dict
    learning_state: dict
    index_stats: dict
    campaign_state: list[dict]
    queue_snapshot: dict
    created_at: str


class HypothesisAnalyticsSchema(BaseModel):
    total: int
    by_domain: dict
    by_status: dict
    by_generation: dict
    avg_confidence: float
    avg_novelty: float
    avg_strategic_value: float
    top_domains: list[str]


class RecursiveMetricsSchema(BaseModel):
    total_hypotheses: int
    max_depth: int
    avg_depth: float
    branching_factor: float
    convergence_rate: float
    depth_distribution: dict


class StrategicTrackingSchema(BaseModel):
    report_id: str
    kpis_met: int
    kpis_missed: int
    overall_health: str
    created_at: str
    kpis: list[dict]


class ExperimentationDiagnosticsSchema(BaseModel):
    campaign_count: int
    total_experiments: int
    overall_success_rate: float
    issue_count: int
    health: str
    issues: list[dict]


class RecursiveGovernanceSchema(BaseModel):
    report_id: str
    compliant: bool
    violation_count: int
    risk_level: str
    created_at: str
    violations: list[dict]


class ExperimentGuardrailSchema(BaseModel):
    report_id: str
    all_passed: bool
    blocked: bool
    created_at: str
    checks: list[dict]


class SafetyBoundarySchema(BaseModel):
    report_id: str
    within_bounds: bool
    hard_stops: list[str]
    warnings: list[str]
    recommended_action: str
    created_at: str


class CausalValidationSchema(BaseModel):
    validation_id: str
    hypothesis_id: str
    approved: bool
    reasons_rejected: list[str]
    confidence: float
    recommendation: str
    validated_at: str


class RecursiveSimReportSchema(BaseModel):
    simulation_id: str
    optimization_result: dict
    causal_simulation: dict
    exploration_session: dict
    summary: dict
    created_at: str


class EvolutionSimReportSchema(BaseModel):
    report_id: str
    recursive_sim: dict
    stress_test: dict
    scalability: dict
    graph_stability: dict
    overall_health: str
    created_at: str


class MemoryEntrySchema(BaseModel):
    archive_id: str
    source_type: str
    source_id: str
    domain: str
    summary: str
    outcome: str
    confidence: float
    impact_score: float
    tags: list[str]
    generation: int
    created_at: str


class PatternReportSchema(BaseModel):
    total_patterns: int
    dominant_cause: str | None
    patterns: list[dict]


class LineageTreeSchema(BaseModel):
    root_id: str
    total_records: int
    max_depth: int
    records: list[dict]
