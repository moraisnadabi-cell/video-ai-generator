"""
Onboarding flow API.

  GET  /api/onboarding/status        — Current progress
  POST /api/onboarding/niche         — Save selected niche
  POST /api/onboarding/complete-step — Advance a step
"""
from __future__ import annotations
import logging
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.billing import OnboardingProgress

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])

NICHES = [
    "curiosidades", "saúde", "tecnologia", "motivação", "história",
    "ciência", "finanças", "humor", "esportes", "moda", "culinária", "educação",
]

STEP_LABELS = {
    0: "Início",
    1: "YouTube conectado",
    2: "Nicho selecionado",
    3: "Primeiro vídeo gerado",
    4: "Primeiro vídeo publicado",
    5: "Concluído",
}


async def _get_or_create(user_id: str, db: AsyncSession) -> OnboardingProgress:
    res = await db.execute(
        select(OnboardingProgress).where(OnboardingProgress.user_id == user_id)
    )
    prog = res.scalar_one_or_none()
    if not prog:
        prog = OnboardingProgress(user_id=user_id)
        db.add(prog)
        await db.commit()
        await db.refresh(prog)
    return prog


@router.get("/status")
async def onboarding_status(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    prog = await _get_or_create(current_user["id"], db)
    return {
        "step_completed": prog.step_completed,
        "youtube_connected": prog.youtube_connected,
        "niche_selected": prog.niche_selected,
        "first_video_generated": prog.first_video_generated,
        "first_video_published": prog.first_video_published,
        "is_complete": prog.completed_at is not None,
        "step_labels": STEP_LABELS,
        "niches": NICHES,
    }


@router.post("/niche")
async def set_niche(
    data: dict = Body(...),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    niche = str(data.get("niche", "")).strip().lower()
    if niche not in NICHES:
        raise HTTPException(
            status_code=400,
            detail=f"Nicho inválido. Opções: {', '.join(NICHES)}",
        )
    prog = await _get_or_create(current_user["id"], db)
    prog.niche_selected = niche
    if prog.step_completed < 2:
        prog.step_completed = 2
    await db.commit()
    return {"ok": True, "niche": niche, "step_completed": prog.step_completed}


@router.post("/complete-step")
async def complete_step(
    data: dict = Body(...),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    step = data.get("step")
    if step not in STEP_LABELS:
        raise HTTPException(status_code=400, detail="Step inválido (0–5).")

    prog = await _get_or_create(current_user["id"], db)

    if step == 1:
        prog.youtube_connected = True
    elif step == 3:
        prog.first_video_generated = True
    elif step == 4:
        prog.first_video_published = True
    elif step == 5 and not prog.completed_at:
        prog.completed_at = datetime.utcnow()

    if step > prog.step_completed:
        prog.step_completed = step

    await db.commit()
    return {"ok": True, "step_completed": prog.step_completed}
