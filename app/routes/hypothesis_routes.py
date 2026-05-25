"""Routes for Phase 17 — Hypothesis Generation & Management."""
from __future__ import annotations
import time
from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from app.database import get_session
from app.models.research.hypothesis_models import HypothesisRecord, HypothesisLineageRecord
from app.schemas.research.responses import (
    GeneratedHypothesisSchema,
    HypothesisTreeSchema,
    HypothesisRankingResponse,
    RankedHypothesisSchema,
    InferenceReportSchema,
    DiscoveryResultSchema,
    PatternReportSchema,
    LineageTreeSchema,
    HypothesisAnalyticsSchema,
    RecursiveMetricsSchema,
)
from app.services.research.hypothesis_generation_engine import generate, generate_async
from app.services.research.recursive_hypothesis_builder import build_tree, build_tree_async
from app.services.research.hypothesis_ranking_engine import rank
from app.services.research.strategic_inference_engine import infer
from app.services.research.optimization_discovery_engine import discover
from app.services.research.causal_pattern_detector import detect as detect_patterns
from app.services.research.hypothesis_lineage_tracker import get_lineage_tracker
from app.services.research.hypothesis_analytics_engine import analyse
from app.services.research.recursive_metrics_engine import compute as compute_metrics

router = APIRouter(prefix="/research/hypotheses", tags=["research-hypotheses"])

_last_generate = 0.0
_COOLDOWN = 10.0


@router.post("/generate", response_model=list[GeneratedHypothesisSchema])
async def generate_hypotheses(body: dict):
    global _last_generate
    if time.time() - _last_generate < _COOLDOWN:
        raise HTTPException(429, "Cooldown active.")
    _last_generate = time.time()

    domain = body.get("domain", "intelligence")
    context = body.get("context", {})
    count = min(int(body.get("count", 3)), 5)
    hypotheses = await generate_async(domain, context, count=count)

    async with get_session() as session:
        for h in hypotheses:
            rec = HypothesisRecord(
                hypothesis_id=h.hypothesis_id,
                parent_id=h.parent_id,
                domain=h.domain,
                statement=h.statement,
                rationale=h.rationale,
                confidence=h.confidence,
                strategic_value=h.strategic_value,
                novelty=h.novelty,
                testability=h.testability,
                rank_score=(h.confidence * 0.25 + h.strategic_value * 0.30 + h.novelty * 0.20 + h.testability * 0.25),
                status="pending",
                generation=h.generation,
                tags=h.tags,
                metadata_={},
            )
            session.add(rec)
        await session.commit()

    return [GeneratedHypothesisSchema(**h.to_dict()) for h in hypotheses]


@router.post("/generate/tree", response_model=HypothesisTreeSchema)
async def generate_tree(body: dict):
    domain = body.get("domain", "intelligence")
    context = body.get("context", {})
    max_depth = min(int(body.get("max_depth", 3)), 4)
    breadth = min(int(body.get("breadth", 2)), 3)

    tree = await build_tree_async(domain, context, max_depth=max_depth, breadth=breadth)

    async with get_session() as session:
        tracker = get_lineage_tracker()
        for h in tree.flatten():
            rec = HypothesisRecord(
                hypothesis_id=h.hypothesis_id,
                parent_id=h.parent_id,
                domain=h.domain,
                statement=h.statement,
                rationale=h.rationale,
                confidence=h.confidence,
                strategic_value=h.strategic_value,
                novelty=h.novelty,
                testability=h.testability,
                rank_score=(h.confidence * 0.25 + h.strategic_value * 0.30 + h.novelty * 0.20 + h.testability * 0.25),
                status="pending",
                generation=h.generation,
                tags=h.tags,
                metadata_={},
            )
            session.add(rec)
            if h.parent_id:
                tracker.record(
                    root_id=tree.root.hypothesis_id,
                    hypothesis_id=h.hypothesis_id,
                    ancestor_ids=[h.parent_id],
                    evolution_step=h.generation,
                    mutation_type="expansion",
                    delta_confidence=0.0,
                )
        await session.commit()

    return HypothesisTreeSchema(**tree.to_dict())


@router.get("/", response_model=list[dict])
async def list_hypotheses(domain: str | None = None, status: str | None = None, limit: int = 50):
    async with get_session() as session:
        stmt = select(HypothesisRecord).limit(limit)
        if domain:
            stmt = stmt.where(HypothesisRecord.domain == domain)
        if status:
            stmt = stmt.where(HypothesisRecord.status == status)
        result = await session.execute(stmt)
        recs = result.scalars().all()
    return [
        {
            "hypothesis_id": r.hypothesis_id, "domain": r.domain,
            "statement": r.statement, "confidence": r.confidence,
            "strategic_value": r.strategic_value, "novelty": r.novelty,
            "testability": r.testability, "rank_score": r.rank_score,
            "status": r.status, "generation": r.generation, "tags": r.tags,
        }
        for r in recs
    ]


@router.post("/rank", response_model=HypothesisRankingResponse)
async def rank_hypotheses(body: dict):
    hypotheses = body.get("hypotheses", [])
    if not hypotheses:
        async with get_session() as session:
            result = await session.execute(select(HypothesisRecord).limit(100))
            recs = result.scalars().all()
            hypotheses = [
                {
                    "hypothesis_id": r.hypothesis_id,
                    "confidence": r.confidence,
                    "strategic_value": r.strategic_value,
                    "novelty": r.novelty,
                    "testability": r.testability,
                }
                for r in recs
            ]

    ranked = rank(hypotheses)
    return HypothesisRankingResponse(
        total=len(ranked),
        ranked=[RankedHypothesisSchema(**r.to_dict()) for r in ranked],
    )


@router.post("/infer", response_model=InferenceReportSchema)
async def strategic_infer(body: dict):
    hypothesis_id = body.get("hypothesis_id", "")
    statement     = body.get("statement", "")
    confidence    = float(body.get("confidence", 0.5))
    report = infer(hypothesis_id, statement, confidence)
    return InferenceReportSchema(**report.to_dict())


@router.post("/discover-optimizations", response_model=DiscoveryResultSchema)
async def discover_optimizations(body: dict):
    ranked_hypotheses = body.get("ranked_hypotheses", [])
    if not ranked_hypotheses:
        async with get_session() as session:
            result = await session.execute(select(HypothesisRecord).limit(50))
            recs = result.scalars().all()
            ranked_hypotheses = [
                {
                    "hypothesis_id": r.hypothesis_id,
                    "rank_score": r.rank_score,
                    "strategic_value": r.strategic_value,
                    "novelty": r.novelty,
                    "testability": r.testability,
                    "statement": r.statement,
                }
                for r in recs
            ]
    result = discover(ranked_hypotheses)
    return DiscoveryResultSchema(**result.to_dict())


@router.post("/causal-patterns", response_model=PatternReportSchema)
async def detect_causal_patterns(body: dict):
    causal_records = body.get("causal_records", [])
    report = detect_patterns(causal_records)
    return PatternReportSchema(**report.to_dict())


@router.get("/lineage/{root_id}", response_model=LineageTreeSchema)
async def get_lineage(root_id: str):
    tracker = get_lineage_tracker()
    tree = tracker.get_tree(root_id)
    if not tree:
        raise HTTPException(404, f"Lineage tree not found for root_id={root_id}")
    return LineageTreeSchema(**tree.to_dict())


@router.get("/analytics", response_model=HypothesisAnalyticsSchema)
async def hypothesis_analytics():
    async with get_session() as session:
        result = await session.execute(select(HypothesisRecord).limit(500))
        recs = result.scalars().all()
    hypotheses = [
        {
            "hypothesis_id": r.hypothesis_id, "domain": r.domain,
            "status": r.status, "generation": r.generation,
            "confidence": r.confidence, "novelty": r.novelty,
            "strategic_value": r.strategic_value,
        }
        for r in recs
    ]
    report = analyse(hypotheses)
    return HypothesisAnalyticsSchema(**report.to_dict())


@router.get("/recursive-metrics", response_model=RecursiveMetricsSchema)
async def recursive_metrics():
    async with get_session() as session:
        result = await session.execute(select(HypothesisRecord).limit(500))
        recs = result.scalars().all()
    hypotheses = [
        {
            "hypothesis_id": r.hypothesis_id,
            "parent_id": r.parent_id,
            "generation": r.generation,
            "status": r.status,
        }
        for r in recs
    ]
    metrics = compute_metrics(hypotheses)
    return RecursiveMetricsSchema(**metrics.to_dict())
