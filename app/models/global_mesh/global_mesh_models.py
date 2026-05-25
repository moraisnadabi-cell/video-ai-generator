"""DB models — Phase 21 Global Cognitive Mesh Infrastructure."""
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Boolean, JSON, DateTime, Text

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class MeshTopologyRecord(Base):
    __tablename__ = "gm_mesh_topologies"
    id                             = Column(Integer, primary_key=True, autoincrement=True)
    topology_id                    = Column(String(64), unique=True, index=True)
    mesh_name                      = Column(String(255), index=True)
    region_nodes                   = Column(JSON)
    total_regions                  = Column(Integer)
    average_inter_region_latency_ms = Column(Float)
    mesh_coverage_pct              = Column(Float)
    routing_strategy               = Column(String(32))
    hot_spots                      = Column(JSON)
    cold_regions                   = Column(JSON)
    recommended_expansions         = Column(JSON)
    global_intelligence_score      = Column(Float)
    confidence                     = Column(Float)
    source                         = Column(String(32))
    created_at                     = Column(DateTime(timezone=True), default=_now, index=True)


class GlobalCognitionRecord(Base):
    __tablename__ = "gm_cognition_states"
    id                            = Column(Integer, primary_key=True, autoincrement=True)
    state_id                      = Column(String(64), unique=True, index=True)
    domain                        = Column(String(255), index=True)
    timestamp_utc                 = Column(String(64))
    active_signals                = Column(JSON)
    global_insight_synthesis      = Column(Text)
    emergent_patterns             = Column(JSON)
    cognitive_load_distribution   = Column(JSON)
    knowledge_convergence_score   = Column(Float)
    consensus_intelligence_level  = Column(Float)
    divergence_alerts             = Column(JSON)
    top_global_opportunities      = Column(JSON)
    confidence                    = Column(Float)
    source                        = Column(String(32))
    created_at                    = Column(DateTime(timezone=True), default=_now, index=True)


class RegionalAdaptationRecord(Base):
    __tablename__ = "gm_regional_adaptations"
    id                         = Column(Integer, primary_key=True, autoincrement=True)
    adaptation_id              = Column(String(64), unique=True, index=True)
    region                     = Column(String(64), index=True)
    content_topic              = Column(String(255), index=True)
    localization_score         = Column(Float)
    platform_priority_order    = Column(JSON)
    language_strategy          = Column(Text)
    cultural_dos               = Column(JSON)
    cultural_donts             = Column(JSON)
    tone_adjustment            = Column(Text)
    format_recommendations     = Column(JSON)
    regulatory_notes           = Column(JSON)
    estimated_reach_multiplier = Column(Float)
    confidence                 = Column(Float)
    source                     = Column(String(32))
    created_at                 = Column(DateTime(timezone=True), default=_now, index=True)


class FederationStateRecord(Base):
    __tablename__ = "gm_federation_states"
    id                           = Column(Integer, primary_key=True, autoincrement=True)
    federation_id                = Column(String(64), unique=True, index=True)
    federation_name              = Column(String(255), index=True)
    clusters                     = Column(JSON)
    federated_intelligence_score = Column(Float)
    consensus_reach_time_ms      = Column(Integer)
    privacy_preservation_level   = Column(String(64))
    trust_network_health         = Column(Float)
    outlier_clusters             = Column(JSON)
    federated_insights           = Column(JSON)
    synchronization_efficiency   = Column(Float)
    conflict_resolution_policy   = Column(Text)
    confidence                   = Column(Float)
    source                       = Column(String(32))
    created_at                   = Column(DateTime(timezone=True), default=_now, index=True)


class OrchestrationStateRecord(Base):
    __tablename__ = "gm_orchestration_states"
    id                       = Column(Integer, primary_key=True, autoincrement=True)
    orchestration_id         = Column(String(64), unique=True, index=True)
    workload_name            = Column(String(255), index=True)
    global_throughput_rps    = Column(Integer)
    active_tasks             = Column(JSON)
    region_utilization       = Column(JSON)
    sla_compliance_rate      = Column(Float)
    failed_tasks_rate        = Column(Float)
    average_latency_ms       = Column(Float)
    peak_load_region         = Column(String(64))
    failover_events          = Column(JSON)
    global_queue_depth       = Column(Integer)
    orchestration_efficiency = Column(Float)
    scaling_recommendations  = Column(JSON)
    confidence               = Column(Float)
    source                   = Column(String(32))
    created_at               = Column(DateTime(timezone=True), default=_now, index=True)


class ResilienceReportRecord(Base):
    __tablename__ = "gm_resilience_reports"
    id                                  = Column(Integer, primary_key=True, autoincrement=True)
    report_id                           = Column(String(64), unique=True, index=True)
    mesh_name                           = Column(String(255), index=True)
    zones                               = Column(JSON)
    global_resilience_score             = Column(Float)
    cascade_failure_risk                = Column(Float)
    mean_time_to_recover_sec            = Column(Integer)
    mean_time_between_failures_hr       = Column(Integer)
    single_region_failure_impact        = Column(String(32))
    multi_region_failure_impact         = Column(String(32))
    redundancy_gaps                     = Column(JSON)
    chaos_engineering_recommendations   = Column(JSON)
    recovery_playbooks                  = Column(JSON)
    global_sla_achievable               = Column(Float)
    confidence                          = Column(Float)
    source                              = Column(String(32))
    created_at                          = Column(DateTime(timezone=True), default=_now, index=True)
