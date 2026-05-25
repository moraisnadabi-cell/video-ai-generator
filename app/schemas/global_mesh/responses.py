"""Pydantic schemas — Phase 21 Global Cognitive Mesh Infrastructure."""
from __future__ import annotations
from pydantic import BaseModel, ConfigDict
from typing import Any


class _NsBase(BaseModel):
    model_config = ConfigDict(protected_namespaces=())


# ── Multi-Region Mesh ─────────────────────────────────────────────────────────

class RegionNodeSchema(BaseModel):
    node_id: str
    region_code: str
    region_name: str
    city: str
    base_latency_ms: int
    current_load: float
    capacity: float
    intelligence_density: float
    data_sovereignty: list[str]
    active: bool


class MeshTopologySchema(BaseModel):
    topology_id: str
    mesh_name: str
    region_nodes: list[RegionNodeSchema]
    total_regions: int
    average_inter_region_latency_ms: float
    mesh_coverage_pct: float
    routing_strategy: str
    hot_spots: list[str]
    cold_regions: list[str]
    recommended_expansions: list[str]
    global_intelligence_score: float
    confidence: float
    source: str


# ── Global Cognition ──────────────────────────────────────────────────────────

class CognitionSignalSchema(BaseModel):
    signal_id: str
    region: str
    signal_type: str
    strength: float
    global_relevance: float
    content: str
    propagation_speed: str


class GlobalCognitionSchema(BaseModel):
    state_id: str
    timestamp_utc: str
    active_signals: list[CognitionSignalSchema]
    global_insight_synthesis: str
    emergent_patterns: list[str]
    cognitive_load_distribution: dict[str, Any]
    knowledge_convergence_score: float
    consensus_intelligence_level: float
    divergence_alerts: list[str]
    top_global_opportunities: list[str]
    confidence: float
    source: str


# ── Regional Adaptation ───────────────────────────────────────────────────────

class RegionalAdaptationSchema(BaseModel):
    adaptation_id: str
    region: str
    content_topic: str
    localization_score: float
    platform_priority_order: list[str]
    language_strategy: str
    cultural_dos: list[str]
    cultural_donts: list[str]
    tone_adjustment: str
    format_recommendations: list[str]
    regulatory_notes: list[str]
    estimated_reach_multiplier: float
    confidence: float
    source: str


# ── Cluster Federation ────────────────────────────────────────────────────────

class ClusterNodeSchema(BaseModel):
    cluster_id: str
    name: str
    region: str
    member_count: int
    local_intelligence_score: float
    data_sovereignty_compliant: bool
    federation_trust_score: float
    contribution_weight: float
    last_sync_ago_min: int


class FederationStateSchema(BaseModel):
    federation_id: str
    federation_name: str
    clusters: list[ClusterNodeSchema]
    federated_intelligence_score: float
    consensus_reach_time_ms: int
    privacy_preservation_level: str
    trust_network_health: float
    outlier_clusters: list[str]
    federated_insights: list[str]
    synchronization_efficiency: float
    conflict_resolution_policy: str
    confidence: float
    source: str


# ── Distributed Orchestration ─────────────────────────────────────────────────

class WorkloadTaskSchema(BaseModel):
    task_id: str
    task_type: str
    assigned_region: str
    priority: int
    estimated_ms: int
    sla_threshold_ms: int
    status: str
    retry_count: int


class OrchestrationStateSchema(BaseModel):
    orchestration_id: str
    global_throughput_rps: int
    active_tasks: list[WorkloadTaskSchema]
    region_utilization: dict[str, Any]
    sla_compliance_rate: float
    failed_tasks_rate: float
    average_latency_ms: float
    peak_load_region: str
    failover_events: list[str]
    global_queue_depth: int
    orchestration_efficiency: float
    scaling_recommendations: list[str]
    confidence: float
    source: str


# ── Resilience ────────────────────────────────────────────────────────────────

class ResilienceZoneSchema(BaseModel):
    zone_id: str
    name: str
    region: str
    redundancy_level: int
    failover_rto_seconds: int
    failover_rpo_seconds: int
    health_score: float
    last_incident_ago_days: int
    chaos_tested: bool
    known_vulnerabilities: list[str]


class ResilienceReportSchema(BaseModel):
    report_id: str
    mesh_name: str
    zones: list[ResilienceZoneSchema]
    global_resilience_score: float
    cascade_failure_risk: float
    mean_time_to_recover_sec: int
    mean_time_between_failures_hr: int
    single_region_failure_impact: str
    multi_region_failure_impact: str
    redundancy_gaps: list[str]
    chaos_engineering_recommendations: list[str]
    recovery_playbooks: list[str]
    global_sla_achievable: float
    confidence: float
    source: str


# ── History ───────────────────────────────────────────────────────────────────

class GlobalMeshHistorySchema(BaseModel):
    mesh_topologies: list[dict]
    cognition_states: list[dict]
    regional_adaptations: list[dict]
    federation_states: list[dict]
    orchestration_states: list[dict]
    resilience_reports: list[dict]
    total_records: int
