"""Routes for Phase 17 — Discovery & Exploration."""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from app.database import get_session
from app.models.research.causal_models import DiscoveryRecord
from app.schemas.research.responses import (
    DiscoverySchema,
    FrontierReportSchema,
    BlindspotReportSchema,
    ExplorationSessionSchema,
    NovelStrategySchema,
    ResearchGraphSchema,
    GraphObservabilitySchema,
    KnowledgeMapSummarySchema,
)
from app.services.research.discovery_engine import discover_from_experiments
from app.services.research.frontier_exploration_system import map_frontier
from app.services.research.blindspot_detection_engine import detect as detect_blindspots
from app.services.research.recursive_exploration_manager import run_exploration
from app.services.research.novel_strategy_generator import generate as gen_strategy
from app.services.research.research_graph_engine import build_from_hypotheses
from app.services.research.graph_observability_engine import observe
from app.services.research.strategic_knowledge_mapper import map_knowledge
from app.services.research.temporal_research_graph import get_tracker

router = APIRouter(prefix="/research/discovery", tags=["research-discovery"])


@router.post("/discover", response_model=list[DiscoverySchema])
async def discover_from_exps(body: dict):
    experiments = body.get("experiments", [])
    domain = body.get("domain", "intelligence")
    discoveries = discover_from_experiments(experiments, domain)

    async with get_session() as session:
        for d in discoveries:
            rec = DiscoveryRecord(
                discovery_id=d.discovery_id,
                discovery_type=d.discovery_type,
                domain=d.domain,
                description=d.description,
                impact_score=d.impact_score,
                novelty_score=d.novelty_score,
                actionability=d.actionability,
                evidence=d.evidence,
                recommendations=d.recommendations,
            )
            session.add(rec)
        await session.commit()

    return [DiscoverySchema(**d.to_dict()) for d in discoveries]


@router.get("/discoveries", response_model=list[dict])
async def list_discoveries(domain: str | None = None, limit: int = 50):
    async with get_session() as session:
        stmt = select(DiscoveryRecord).limit(limit)
        if domain:
            stmt = stmt.where(DiscoveryRecord.domain == domain)
        result = await session.execute(stmt)
        recs = result.scalars().all()
    return [
        {
            "discovery_id": r.discovery_id, "discovery_type": r.discovery_type,
            "domain": r.domain, "description": r.description,
            "impact_score": r.impact_score, "novelty_score": r.novelty_score,
            "actionability": r.actionability,
        }
        for r in recs
    ]


@router.get("/frontier", response_model=FrontierReportSchema)
async def get_frontier(domain: str = "intelligence", hypothesis_count: int = 0):
    if hypothesis_count == 0:
        async with get_session() as session:
            from app.models.research.hypothesis_models import HypothesisRecord
            result = await session.execute(select(HypothesisRecord).limit(1000))
            hypothesis_count = len(result.scalars().all())
    report = map_frontier(domain, hypothesis_count)
    return FrontierReportSchema(**report.to_dict())


@router.post("/blindspots", response_model=BlindspotReportSchema)
async def detect_blindspot(body: dict):
    hypotheses = body.get("hypotheses", [])
    experiments = body.get("experiments", [])
    target_domains = body.get("target_domains")
    report = detect_blindspots(hypotheses, experiments, target_domains)
    return BlindspotReportSchema(**report.to_dict())


@router.post("/explore", response_model=ExplorationSessionSchema)
async def recursive_explore(body: dict):
    domain = body.get("domain", "intelligence")
    hypotheses = body.get("hypotheses", [])
    experiments = body.get("experiments", [])
    max_cycles = min(int(body.get("max_cycles", 3)), 6)
    session_result = run_exploration(domain, hypotheses, experiments, max_cycles)
    return ExplorationSessionSchema(**session_result.to_dict())


@router.post("/novel-strategies", response_model=list[NovelStrategySchema])
async def generate_novel_strategies(body: dict):
    domain = body.get("domain", "intelligence")
    source = body.get("source", "frontier")
    count = min(int(body.get("count", 2)), 3)
    strategies = gen_strategy(domain, source, count)
    return [NovelStrategySchema(**s.to_dict()) for s in strategies]


@router.post("/graph/build", response_model=ResearchGraphSchema)
async def build_research_graph(body: dict):
    domain = body.get("domain", "intelligence")
    hypotheses = body.get("hypotheses", [])
    if not hypotheses:
        async with get_session() as session:
            from app.models.research.hypothesis_models import HypothesisRecord
            result = await session.execute(select(HypothesisRecord).limit(100))
            recs = result.scalars().all()
            hypotheses = [
                {
                    "hypothesis_id": r.hypothesis_id, "parent_id": r.parent_id,
                    "statement": r.statement, "rank_score": r.rank_score,
                    "confidence": r.confidence, "generation": r.generation,
                }
                for r in recs
            ]
    g = build_from_hypotheses(hypotheses, domain)
    tracker = get_tracker()
    tracker.snapshot(g)
    return ResearchGraphSchema(**g.to_dict())


@router.get("/graph/observe/{graph_id}", response_model=GraphObservabilitySchema)
async def observe_graph(graph_id: str):
    from app.services.research.research_graph_engine import create_graph
    g = create_graph("observed")
    g.graph_id = graph_id
    obs = observe(g)
    return GraphObservabilitySchema(**obs.to_dict())
