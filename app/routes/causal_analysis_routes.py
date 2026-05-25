"""Routes for Phase 17 — Causal Testing & Analysis."""
from __future__ import annotations
import time
from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from app.database import get_session
from app.models.research.causal_models import CausalTestRecord
from app.schemas.research.responses import (
    CausalTestResultSchema,
    FalsificationAttemptSchema,
    ContradictionReportSchema,
    CausalConfidenceSchema,
    RefinementResultSchema,
    CausalSimReportSchema,
    CausalValidationSchema,
)
from app.services.research.causal_testing_engine import run_test
from app.services.research.falsification_framework import attempt_falsification
from app.services.research.contradiction_detector import detect as detect_contradictions
from app.services.research.causal_confidence_engine import compute as compute_confidence
from app.services.research.recursive_causal_refinement import refine
from app.services.research.strategic_causality_simulator import run as run_causal_sim
from app.services.research.causal_validation_guardrails import validate as validate_causal

router = APIRouter(prefix="/research/causal", tags=["research-causal"])

_last_test = 0.0
_COOLDOWN = 10.0


@router.post("/test", response_model=CausalTestResultSchema)
async def run_causal_test(body: dict):
    global _last_test
    if time.time() - _last_test < _COOLDOWN:
        raise HTTPException(429, "Cooldown active.")
    _last_test = time.time()

    result = run_test(
        hypothesis_id=body.get("hypothesis_id", ""),
        cause=body.get("cause", ""),
        effect=body.get("effect", ""),
        test_type=body.get("test_type", "correlation"),
        variables=body.get("variables", {}),
        group_a=body.get("group_a"),   # list[float] — real observations
        group_b=body.get("group_b"),   # list[float] — real observations
    )

    async with get_session() as session:
        rec = CausalTestRecord(
            test_id=result.test_id,
            hypothesis_id=result.hypothesis_id,
            cause=result.cause,
            effect=result.effect,
            test_type=result.test_type,
            confidence=result.confidence,
            p_value=result.p_value,
            effect_size=result.effect_size,
            falsified=result.falsified,
            contradictions=result.contradictions,
            variables=result.variables,
            result_data=result.result_data,
        )
        session.add(rec)
        await session.commit()

    return CausalTestResultSchema(**result.to_dict())


@router.post("/falsify", response_model=list[FalsificationAttemptSchema])
async def falsify_hypothesis(body: dict):
    attempts = attempt_falsification(
        hypothesis_id=body.get("hypothesis_id", ""),
        statement=body.get("statement", ""),
        cause=body.get("cause", ""),
        effect=body.get("effect", ""),
    )
    return [FalsificationAttemptSchema(**a.to_dict()) for a in attempts]


@router.post("/contradictions", response_model=ContradictionReportSchema)
async def detect_contradictions_endpoint(body: dict):
    hypotheses = body.get("hypotheses", [])
    causal_tests = body.get("causal_tests", [])
    if not causal_tests:
        async with get_session() as session:
            result = await session.execute(select(CausalTestRecord).limit(200))
            causal_tests = [
                {
                    "test_id": r.test_id, "hypothesis_id": r.hypothesis_id,
                    "falsified": r.falsified, "confidence": r.confidence,
                }
                for r in result.scalars().all()
            ]
    report = detect_contradictions(hypotheses, causal_tests)
    return ContradictionReportSchema(**report.to_dict())


@router.get("/confidence/{hypothesis_id}", response_model=CausalConfidenceSchema)
async def get_causal_confidence(hypothesis_id: str):
    async with get_session() as session:
        result = await session.execute(
            select(CausalTestRecord).where(CausalTestRecord.hypothesis_id == hypothesis_id)
        )
        recs = result.scalars().all()
    test_results = [
        {"confidence": r.confidence, "p_value": r.p_value, "effect_size": r.effect_size, "falsified": r.falsified}
        for r in recs
    ]
    score = compute_confidence(hypothesis_id, test_results)
    return CausalConfidenceSchema(**score.to_dict())


@router.post("/refine", response_model=RefinementResultSchema)
async def refine_causal(body: dict):
    result = refine(
        hypothesis_id=body.get("hypothesis_id", ""),
        cause=body.get("cause", ""),
        effect=body.get("effect", ""),
        max_cycles=min(int(body.get("max_cycles", 3)), 4),
    )
    return RefinementResultSchema(**result.to_dict())


@router.post("/simulate", response_model=CausalSimReportSchema)
async def causal_simulate(body: dict):
    report = run_causal_sim(
        hypothesis_id=body.get("hypothesis_id", ""),
        cause=body.get("cause", ""),
        effect=body.get("effect", ""),
    )
    return CausalSimReportSchema(**report.to_dict())


@router.post("/validate", response_model=CausalValidationSchema)
async def validate_causal_claim(body: dict):
    hypothesis_id = body.get("hypothesis_id", "")
    test_results = body.get("test_results", [])
    if not test_results:
        async with get_session() as session:
            result = await session.execute(
                select(CausalTestRecord).where(CausalTestRecord.hypothesis_id == hypothesis_id)
            )
            recs = result.scalars().all()
            test_results = [
                {"confidence": r.confidence, "p_value": r.p_value, "effect_size": r.effect_size}
                for r in recs
            ]
    result = validate_causal(hypothesis_id, test_results)
    return CausalValidationSchema(**result.to_dict())


@router.get("/tests", response_model=list[dict])
async def list_causal_tests(hypothesis_id: str | None = None, limit: int = 50):
    async with get_session() as session:
        stmt = select(CausalTestRecord).limit(limit)
        if hypothesis_id:
            stmt = stmt.where(CausalTestRecord.hypothesis_id == hypothesis_id)
        result = await session.execute(stmt)
        recs = result.scalars().all()
    return [
        {
            "test_id": r.test_id, "hypothesis_id": r.hypothesis_id,
            "cause": r.cause, "effect": r.effect,
            "test_type": r.test_type, "confidence": r.confidence,
            "p_value": r.p_value, "effect_size": r.effect_size,
            "falsified": r.falsified,
        }
        for r in recs
    ]
