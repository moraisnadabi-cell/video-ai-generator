"""
Pydantic response schemas for Phase 16 — Cognitive Economy & Resource Market Layer.
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


# ── Marketplace ───────────────────────────────────────────────────────────────

class TradeRecordOut(BaseModel):
    trade_id:      str
    resource_type: str
    quantity:      float
    price:         float
    provider:      str
    requester:     str
    ts:            float


class MarketplaceStateOut(BaseModel):
    state_id:       str
    total_offers:   int
    total_requests: int
    active_trades:  int
    total_volume:   float
    prices:         Dict[str, float]
    scarcity_index: Dict[str, float]
    supply_demand:  Dict[str, Dict[str, float]]
    recent_trades:  List[Dict[str, Any]]
    market_health:  float
    arbitrage_ops:  int
    explanation:    str


class RegistrySnapshotOut(BaseModel):
    snapshot_id:     str
    total_resources: int
    by_type:         Dict[str, Dict[str, float]]
    scarcity_alerts: List[Dict[str, Any]]
    healthy_count:   int
    scarce_count:    int
    critical_count:  int
    overall_health:  float
    explanation:     str


class ExchangeStateOut(BaseModel):
    state_id:      str
    bid_book:      Dict[str, List[Dict[str, Any]]]
    ask_book:      Dict[str, List[Dict[str, Any]]]
    spread:        Dict[str, float]
    last_prices:   Dict[str, float]
    volume_24h:    float
    trade_count:   int
    recent_trades: List[Dict[str, Any]]
    explanation:   str


class ScarcityReportOut(BaseModel):
    report_id:           str
    signals:             List[Dict[str, Any]]
    aggregate_index:     float
    critical_types:      List[str]
    warning_types:       List[str]
    realloc_recommended: bool
    explanation:         str
    ts:                  float


class PriorityQueueStateOut(BaseModel):
    state_id:      str
    queues:        Dict[str, List[Dict[str, Any]]]
    queue_depths:  Dict[str, int]
    sla_pressure:  Dict[str, float]
    expired_purged: int
    explanation:   str


class MarketplaceOrderRequest(BaseModel):
    resource_type:   str
    quantity:        float
    price:           float
    provider:        str = "system"
    tier:            str = "standard"


class MarketplaceBuyRequest(BaseModel):
    resource_type:   str
    quantity:        float
    max_price:       float
    requester:       str
    priority:        float = 0.5
    strategic_value: float = 0.5


# ── Compute Allocation ────────────────────────────────────────────────────────

class AllocationGrantOut(BaseModel):
    grant_id:        str
    agent_id:        str
    resource_type:   str
    requested:       float
    granted:         float
    grant_ratio:     float
    strategic_score: float
    priority_rank:   str
    reason:          str


class AllocationPlanOut(BaseModel):
    plan_id:             str
    grants:              List[AllocationGrantOut]
    efficiency_report:   Dict[str, Any]
    optimization_plan:   Dict[str, Any]
    scaling_plan:        Dict[str, Any]
    total_granted:       Dict[str, float]
    total_requested:     Dict[str, float]
    satisfaction_rate:   float
    fairness_violations: List[str]
    explanation:         str


class EfficiencyReportOut(BaseModel):
    report_id:          str
    records:            List[Dict[str, Any]]
    global_efficiency:  float
    wasted_compute:     float
    fragmented_agents:  List[str]
    idle_agents:        List[str]
    reclaim_potential:  float
    explanation:        str
    ts:                 float


class ScalingPlanOut(BaseModel):
    plan_id:    str
    decisions:  List[Dict[str, Any]]
    scaled_out: List[str]
    scaled_in:  List[str]
    held:       List[str]
    net_delta:  float
    explanation: str


class AllocateRequest(BaseModel):
    requests:          List[Dict[str, Any]]
    available_by_type: Dict[str, float]


# ── Negotiation ───────────────────────────────────────────────────────────────

class NegotiationOutcomeOut(BaseModel):
    negotiation_id: str
    initiator:      str
    parties:        List[str]
    resource_type:  str
    requested_qty:  float
    agreed_qty:     Optional[float]
    agreed_price:   Optional[float]
    outcome:        str
    protocol:       str
    rounds:         int
    duration_ms:    float
    conflict_flags: List[str]
    incentive_adj:  float
    explanation:    str


class NegotiationBatchOut(BaseModel):
    batch_id:     str
    outcomes:     List[NegotiationOutcomeOut]
    success_count: int
    fail_count:   int
    patterns:     List[Dict[str, Any]]
    explanation:  str


class AuctionResultOut(BaseModel):
    auction_id:       str
    protocol:         str
    resource_type:    str
    winner_id:        Optional[str]
    winning_bid:      float
    clearing_price:   float
    quantity_cleared: float
    all_bids:         List[Dict[str, Any]]
    surplus:          float
    efficiency:       float
    explanation:      str


class IncentiveSummaryOut(BaseModel):
    summary_id:  str
    agents:      List[Dict[str, Any]]
    top_agents:  List[str]
    poor_agents: List[str]
    avg_score:   float
    explanation: str


class ResolutionReportOut(BaseModel):
    report_id:       str
    conflicts:       List[Dict[str, Any]]
    resolutions:     List[Dict[str, Any]]
    total_conflicts: int
    resolved_count:  int
    unresolved:      List[str]
    explanation:     str


class NegotiateRequest(BaseModel):
    initiator:     str
    parties:       List[str]
    resource_type: str
    requested_qty: float
    bids:          List[Dict[str, Any]]
    available:     float


class BatchNegotiateRequest(BaseModel):
    negotiations:      List[Dict[str, Any]]
    available_by_type: Dict[str, float]


class AuctionRequest(BaseModel):
    bids:          List[Dict[str, Any]]
    resource_type: str
    protocol:      str = "sealed_bid_first_price"


# ── Budget ────────────────────────────────────────────────────────────────────

class AgentBudgetOut(BaseModel):
    agent_id:    str
    budget_type: str
    allocated:   float
    spent:       float
    reserved:    float
    remaining:   float
    utilization: float


class BudgetCycleResultOut(BaseModel):
    cycle_id:           str
    budgets:            List[AgentBudgetOut]
    balance_report:     Dict[str, Any]
    roi_report:         Dict[str, Any]
    opp_cost_report:    Dict[str, Any]
    investment_report:  Dict[str, Any]
    total_budget:       float
    total_spent:        float
    total_available:    float
    system_utilization: float
    explanation:        str


class ROIReportOut(BaseModel):
    report_id:      str
    records:        List[Dict[str, Any]]
    avg_roi:        float
    avg_roi_ratio:  float
    excellent_count: int
    poor_count:     int
    total_invested: float
    total_returned: float
    net_gain:       float
    explanation:    str


class BalanceReportOut(BaseModel):
    report_id:          str
    actions:            List[Dict[str, Any]]
    exhausted_agents:   List[str]
    surplus_agents:     List[str]
    total_transferred:  float
    balance_score:      float
    explanation:        str


class AllocateBudgetRequest(BaseModel):
    agent_id:    str
    budget_type: str = "compute"
    amount:      float = 100.0


class BudgetCycleRequest(BaseModel):
    investments: List[Dict[str, Any]] = []
    opp_options: List[Dict[str, Any]] = []


# ── Strategic Scoring ─────────────────────────────────────────────────────────

class ScoredOpportunityOut(BaseModel):
    opportunity_id:  str
    description:     str
    category:        str
    raw_score:       float
    risk_score:      float
    roi_estimate:    float
    ltv_estimate:    float
    time_horizon:    str
    confidence:      float
    composite:       float
    rank:            str
    recommendations: List[str]


class OpportunityScoringResultOut(BaseModel):
    result_id:       str
    opportunities:   List[ScoredOpportunityOut]
    top_opportunity: Optional[str]
    risk_assessment: Dict[str, Any]
    forecast:        Dict[str, Any]
    graph:           Dict[str, Any]
    ltv_predictions: List[Dict[str, Any]]
    portfolio_score: float
    explanation:     str


class EconomicForecastOut(BaseModel):
    forecast_id:            str
    forecasts:              List[Dict[str, Any]]
    rising_types:           List[str]
    stable_types:           List[str]
    declining_types:        List[str]
    budget_pressure_index:  float
    explanation:            str


class RiskAssessmentOut(BaseModel):
    assessment_id:  str
    profiles:       List[Dict[str, Any]]
    avg_risk:       float
    critical_count: int
    high_count:     int
    portfolio_risk: float
    explanation:    str


class GovernanceAssessmentOut(BaseModel):
    assessment_id:     str
    guardrail_report:  Dict[str, Any]
    fairness_report:   Dict[str, Any]
    anomaly_report:    Dict[str, Any]
    enforced_actions:  List[str]
    policy_violations: int
    governance_score:  float
    compliant:         bool
    explanation:       str


class SimulationReportOut(BaseModel):
    suite_id:          str
    negotiation_sim:   Dict[str, Any]
    scarcity_sim:      Dict[str, Any]
    total_passed:      int
    total_failed:      int
    overall_health:    float
    critical_findings: List[str]
    recommendations:   List[str]
    duration_ms:       float
    explanation:       str


class OpportunityScoreRequest(BaseModel):
    opportunities:   List[Dict[str, Any]]
    history_by_type: Optional[Dict[str, List[float]]] = None


class ForecastRequest(BaseModel):
    history_by_type: Dict[str, List[float]]
    horizon:         int = 6


class RiskRequest(BaseModel):
    entities: List[Dict[str, Any]]


# ── Telemetry ─────────────────────────────────────────────────────────────────

class EconomyTelemetryOut(BaseModel):
    snapshot_id:       str
    marketplace:       Dict[str, Any]
    flow_monitor:      Dict[str, Any]
    strategic_metrics: Dict[str, Any]
    diagnostics:       Dict[str, Any]
    economy_health:    float
    alert_level:       str
    active_issues:     int
    explanation:       str
    ts:                float
