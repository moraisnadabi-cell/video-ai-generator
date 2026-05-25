"""
Pydantic response schemas for Phase 12 — Cognitive Autonomous Coordination Layer.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Orchestration schemas ──────────────────────────────────────────────────────

class LayerActivationOut(BaseModel):
    layer: str
    activated: bool
    priority: int
    confidence: float
    rationale: str
    estimated_ms: int


class OrchestrationPlanOut(BaseModel):
    plan_id: str
    channel_id: str
    platform: str
    activations: List[LayerActivationOut]
    active_layers: List[str]
    skipped_layers: List[str]
    orchestration_mode: str
    recursion_depth: int
    overload_detected: bool
    safety_gates_triggered: List[str]
    estimated_total_ms: int
    confidence: float
    explanation: str


# ── Agent routing schemas ──────────────────────────────────────────────────────

class AgentRouteOut(BaseModel):
    agent_id: str
    agent_type: str
    sequence: int
    active: bool
    confidence: float
    capabilities: List[str]
    rationale: str
    deduped: bool


class RoutingPlanOut(BaseModel):
    route_id: str
    channel_id: str
    platform: str
    routes: List[AgentRouteOut]
    active_agents: List[str]
    deduped_agents: List[str]
    skipped_agents: List[str]
    parallel_groups: List[List[str]]
    overall_confidence: float
    urgency_mode: str
    explanation: str


# ── Attention allocation schemas ───────────────────────────────────────────────

class AttentionSignalOut(BaseModel):
    signal_id: str
    source: str
    signal_type: str
    raw_score: float
    attention_score: float
    urgency: str
    amplified: bool
    suppressed: bool
    rationale: str


class AttentionAllocationOut(BaseModel):
    channel_id: str
    platform: str
    focused_signals: List[AttentionSignalOut]
    suppressed_signals: List[AttentionSignalOut]
    attention_threshold: float
    cognitive_load: float
    top_signal_id: Optional[str]
    top_signal_type: Optional[str]
    noise_ratio: float
    explanation: str


# ── Emergent coordination schemas ──────────────────────────────────────────────

class EmergentPatternOut(BaseModel):
    pattern_id: str
    pattern_type: str
    involved_layers: List[str]
    title: str
    description: str
    confidence: float
    leverage: float
    action: str
    derivation: str


class EmergentCoordinationOut(BaseModel):
    channel_id: str
    platform: str
    patterns: List[EmergentPatternOut]
    synergies: List[EmergentPatternOut]
    conflicts: List[EmergentPatternOut]
    top_pattern_id: Optional[str]
    overall_coherence: float
    opportunity_score: float
    explanation: str


# ── Meta-consensus schemas ─────────────────────────────────────────────────────

class ConsensusInputOut(BaseModel):
    source: str
    urgency: str
    confidence: float
    direction: str
    health_score: float
    key_signal: str
    weight: float


class ConflictResolutionOut(BaseModel):
    conflict_id: str
    sources: List[str]
    divergence: str
    resolution: str
    winner: str
    rationale: str


class MetaConsensusOut(BaseModel):
    channel_id: str
    platform: str
    inputs: List[ConsensusInputOut]
    directive: str
    urgency: str
    confidence: float
    conflicts: List[ConflictResolutionOut]
    conflict_count: int
    dominant_source: Optional[str]
    adaptive_weights: Dict[str, float]
    uncertainty_flag: bool
    explanation: str


# ── Self-organizing workflow schemas ───────────────────────────────────────────

class WorkflowMutationOut(BaseModel):
    mutation_id: str
    mutation_type: str
    target_stage: str
    description: str
    before_state: Dict[str, Any]
    after_state: Dict[str, Any]
    estimated_improvement_pct: float
    rationale: str
    rollback_info: str
    safe_to_apply: bool


class ReorganizationPlanOut(BaseModel):
    plan_id: str
    channel_id: str
    original_workflow: List[str]
    proposed_workflow: List[str]
    mutations: List[WorkflowMutationOut]
    applied_mutations: int
    suppressed_mutations: int
    total_improvement_pct: float
    is_stable: bool
    rollback_available: bool
    explanation: str


# ── Live state schemas ─────────────────────────────────────────────────────────

class CognitiveSnapshotOut(BaseModel):
    snapshot_id: str
    channel_id: Optional[str]
    platform: Optional[str]
    active_layers: List[str]
    orchestration_mode: str
    recursion_depth: int
    active_agents: List[str]
    urgency_mode: str
    cognitive_load: float
    is_overloaded: bool
    shed_layers: List[str]
    top_signal_id: Optional[str]
    top_signal_type: Optional[str]
    noise_ratio: float
    emergent_pattern_count: int
    synergy_count: int
    conflict_count: int
    top_pattern_id: Optional[str]
    directive: str
    overall_urgency: str
    meta_confidence: float
    workflow_is_stable: bool
    pending_mutations: int
    overload_detected: bool
    safety_gates: List[str]
    uncertainty_flag: bool
    updated_at: str
    is_stale: bool
    source_layers: List[str]
    explanation: str


# ── Live coordination composite ────────────────────────────────────────────────

class LiveCoordinationOut(BaseModel):
    channel_id: str
    platform: str
    orchestration: OrchestrationPlanOut
    routing: RoutingPlanOut
    attention: AttentionAllocationOut
    emergent: EmergentCoordinationOut
    meta_consensus: MetaConsensusOut
    workflow: ReorganizationPlanOut
    live_state: CognitiveSnapshotOut
    generated_at: datetime


# ── Request schemas ────────────────────────────────────────────────────────────

class RebalanceRequest(BaseModel):
    channel_id: str
    platform: str
    context: Optional[Dict[str, Any]] = None
    signals: Optional[List[Dict[str, Any]]] = None
    consensus_inputs: Optional[List[Dict[str, Any]]] = None
    workflow: Optional[List[str]] = None
    requested_agents: Optional[List[str]] = None
    recursion_depth: int = 0
