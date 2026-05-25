"""
Pydantic response schemas for Phase 13 — Autonomous Evolution & Self-Improvement Layer.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Meta-optimizer schemas ─────────────────────────────────────────────────────

class SystemScoreOut(BaseModel):
    system: str
    score: float
    delta: float
    is_weak: bool
    is_strong: bool
    rationale: str


class RefinementActionOut(BaseModel):
    action_id: str
    target: str
    action_type: str
    current_weight: float
    proposed_weight: float
    delta: float
    rationale: str
    safe_to_apply: bool
    rollback_weight: float


class MetaOptimizationReportOut(BaseModel):
    report_id: str
    channel_id: str
    platform: str
    system_scores: List[SystemScoreOut]
    refinement_actions: List[RefinementActionOut]
    weak_systems: List[str]
    strong_systems: List[str]
    overall_score: float
    efficiency_delta: float
    confidence: float
    mutations_blocked: int
    explanation: str


# ── Consensus evolution schemas ────────────────────────────────────────────────

class WeightCalibrationOut(BaseModel):
    source: str
    current_weight: float
    proposed_weight: float
    delta: float
    rationale: str
    safe_to_apply: bool
    rollback_weight: float


class ConsensusEvolutionOut(BaseModel):
    evolution_id: str
    channel_id: str
    platform: str
    calibrations: List[WeightCalibrationOut]
    current_weights: Dict[str, float]
    proposed_weights: Dict[str, float]
    conflict_reduction_estimate: float
    applied_calibrations: int
    suppressed_calibrations: int
    uncertainty_flag: bool
    confidence: float
    rollback_available: bool
    explanation: str


# ── Orchestration evolution schemas ────────────────────────────────────────────

class PathwayMutationOut(BaseModel):
    mutation_id: str
    mutation_type: str
    target_layer: str
    description: str
    before_topology: List[str]
    after_topology: List[str]
    efficiency_gain: float
    rationale: str
    safe_to_apply: bool
    rollback_topology: List[str]


class OrchestrationEvolutionOut(BaseModel):
    evolution_id: str
    channel_id: str
    platform: str
    current_topology: List[str]
    proposed_topology: List[str]
    mutations: List[PathwayMutationOut]
    total_efficiency_gain: float
    applied_mutations: int
    suppressed_mutations: int
    topology_is_optimal: bool
    rollback_available: bool
    confidence: float
    explanation: str


# ── Performance reflection schemas ─────────────────────────────────────────────

class ReflectionInsightOut(BaseModel):
    insight_id: str
    category: str
    title: str
    description: str
    frequency: int
    confidence: float
    action: str


class PerformanceReflectionOut(BaseModel):
    reflection_id: str
    channel_id: str
    platform: str
    insights: List[ReflectionInsightOut]
    success_patterns: List[str]
    failure_patterns: List[str]
    recurring_mistakes: List[str]
    learning_progress: float
    diminishing_returns_detected: bool
    cycles_analyzed: int
    confidence: float
    strategic_summary: str
    explanation: str


# ── Adaptive calibration schemas ───────────────────────────────────────────────

class ThresholdAdjustmentOut(BaseModel):
    parameter: str
    current_value: float
    proposed_value: float
    delta: float
    min_bound: float
    max_bound: float
    rationale: str
    safe_to_apply: bool
    rollback_value: float
    estimated_impact: str


class CalibrationPlanOut(BaseModel):
    calibration_id: str
    channel_id: str
    platform: str
    adjustments: List[ThresholdAdjustmentOut]
    applied_count: int
    suppressed_count: int
    rollback_state: Dict[str, float]
    overall_sensitivity_shift: str
    confidence: float
    explanation: str


# ── Evolutionary strategy schemas ──────────────────────────────────────────────

class StrategyMutationOut(BaseModel):
    mutation_id: str
    mutation_type: str
    pattern_name: str
    generation_from: int
    generation_to: int
    fitness_delta: float
    rationale: str
    rollback_pattern: str
    safe_to_apply: bool


class GenerationComparisonOut(BaseModel):
    from_generation: int
    to_generation: int
    fitness_from: float
    fitness_to: float
    fitness_delta: float
    winner: str
    key_differences: List[str]


class EvolutionaryStrategyOut(BaseModel):
    strategy_id: str
    channel_id: str
    platform: str
    current_generation: int
    next_generation: int
    mutations: List[StrategyMutationOut]
    comparison: Optional[GenerationComparisonOut]
    superior_patterns: List[str]
    deprecated_patterns: List[str]
    active_patterns: List[str]
    fitness_improvement: float
    confidence: float
    explanation: str


# ── Infrastructure fitness schemas ─────────────────────────────────────────────

class FitnessDimensionOut(BaseModel):
    name: str
    score: float
    weight: float
    is_weak: bool
    is_strong: bool
    rationale: str
    recommendation: str


class FitnessAssessmentOut(BaseModel):
    assessment_id: str
    channel_id: str
    platform: str
    dimensions: List[FitnessDimensionOut]
    dimension_scores: Dict[str, float]
    overall_fitness: float
    health_grade: str
    weak_dimensions: List[str]
    strong_dimensions: List[str]
    recommendations: List[str]
    confidence: float
    explanation: str


# ── Live evolution state schema ────────────────────────────────────────────────

class EvolutionSnapshotOut(BaseModel):
    snapshot_id: str
    channel_id: Optional[str]
    platform: Optional[str]
    cycle_active: bool
    current_generation: int
    cycles_completed: int
    last_cycle_at: Optional[str]
    overall_fitness: float
    health_grade: str
    weak_dimensions: List[str]
    strong_dimensions: List[str]
    pending_mutations: int
    applied_mutations: int
    suppressed_mutations: int
    mutations_blocked: int
    learning_progress: float
    diminishing_returns: bool
    weak_systems: List[str]
    strong_systems: List[str]
    last_calibration_sensitivity: str
    calibration_applied_count: int
    active_strategy_patterns: List[str]
    deprecated_patterns: List[str]
    strategy_generation: int
    cooldown_active: bool
    cooldown_until: Optional[str]
    anti_runaway_depth: int
    overall_confidence: float
    uncertainty_flag: bool
    explanation: str
    updated_at: str
    is_stale: bool
    source_layers: List[str]


# ── Full evolution cycle composite ─────────────────────────────────────────────

class EvolutionCycleOut(BaseModel):
    cycle_id: str
    channel_id: str
    platform: str
    meta_optimization: MetaOptimizationReportOut
    consensus_evolution: ConsensusEvolutionOut
    orchestration_evolution: OrchestrationEvolutionOut
    performance_reflection: PerformanceReflectionOut
    calibration: CalibrationPlanOut
    strategy: EvolutionaryStrategyOut
    fitness: FitnessAssessmentOut
    live_state: EvolutionSnapshotOut
    cooldown_applied: bool
    generated_at: datetime


# ── Request schemas ────────────────────────────────────────────────────────────

class RunCycleRequest(BaseModel):
    channel_id: str
    platform: str
    context: Optional[Dict[str, Any]] = None
    current_topology: Optional[List[str]] = None
    active_patterns: Optional[List[str]] = None
    current_generation: int = 1
    force: bool = False       # bypass cooldown (admin override)
