"""
API pública v1 — acesso programático B2B / white-label.

  Gestão de chaves (auth de sessão normal):
    POST   /api/v1/keys           — cria chave (mostra o segredo UMA vez)
    GET    /api/v1/keys           — lista chaves do usuário
    DELETE /api/v1/keys/{key_id}  — revoga chave

  Geração (auth por header X-API-Key):
    GET    /api/v1/me             — valida a chave e retorna info
    POST   /api/v1/generate       — gera Short (mesmo body de /video/generate)
    POST   /api/v1/generate-longform — gera vídeo longo 16:9
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.auth.dependencies import get_current_user
from app.auth.api_key_auth import get_api_user
from app.database import get_db_ctx
from app.models.video_request import VideoRequest, VideoResponse, LongFormRequest, LongFormResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["api-v1"])

_MAX_KEYS_PER_USER = 10


# ── Gestão de chaves (auth de sessão) ─────────────────────────────────────────

@router.post("/keys", summary="Criar nova API key")
async def create_key(body: dict, user: dict = Depends(get_current_user)):
    from app.models.api_key import ApiKey

    name = (body.get("name") or "default")[:120]
    brand = (body.get("brand_name") or None)
    rate = int(body.get("rate_limit_per_hour", 60))
    rate = max(1, min(rate, 1000))

    async with get_db_ctx() as session:
        count = len((await session.execute(
            select(ApiKey).where(ApiKey.user_id == user["id"])
        )).scalars().all())
        if count >= _MAX_KEYS_PER_USER:
            raise HTTPException(status_code=400, detail=f"Limite de {_MAX_KEYS_PER_USER} chaves atingido.")

        raw = ApiKey.generate_raw()
        key = ApiKey(
            user_id=user["id"], name=name, brand_name=brand,
            key_hash=ApiKey.hash_key(raw), prefix=ApiKey.prefix_of(raw),
            rate_limit_per_hour=rate,
        )
        session.add(key)
        await session.commit()
        key_id = key.id

    # O segredo só é retornado AGORA — não é recuperável depois.
    return {
        "id": key_id,
        "api_key": raw,
        "name": name,
        "brand_name": brand,
        "rate_limit_per_hour": rate,
        "warning": "Guarde esta chave agora — ela não será exibida novamente.",
    }


@router.get("/keys", summary="Listar API keys do usuário")
async def list_keys(user: dict = Depends(get_current_user)):
    from app.models.api_key import ApiKey

    async with get_db_ctx() as session:
        rows = (await session.execute(
            select(ApiKey).where(ApiKey.user_id == user["id"]).order_by(ApiKey.created_at.desc())
        )).scalars().all()

    return {
        "keys": [
            {
                "id": k.id, "name": k.name, "prefix": k.prefix + "…",
                "brand_name": k.brand_name, "active": k.active,
                "rate_limit_per_hour": k.rate_limit_per_hour,
                "request_count": k.request_count,
                "created_at": k.created_at.isoformat() if k.created_at else None,
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            }
            for k in rows
        ]
    }


@router.delete("/keys/{key_id}", summary="Revogar API key")
async def revoke_key(key_id: str, user: dict = Depends(get_current_user)):
    from app.models.api_key import ApiKey

    async with get_db_ctx() as session:
        key = (await session.execute(
            select(ApiKey).where(ApiKey.id == key_id, ApiKey.user_id == user["id"])
        )).scalar_one_or_none()
        if not key:
            raise HTTPException(status_code=404, detail="Chave não encontrada.")
        key.active = False
        await session.commit()
    return {"status": "revoked", "id": key_id}


# ── Validação ─────────────────────────────────────────────────────────────────

@router.get("/me", summary="Validar API key")
async def whoami(api_user: dict = Depends(get_api_user)):
    return {
        "authenticated": True,
        "user_id": api_user["id"],
        "brand_name": api_user.get("_brand_name"),
        "via": "api_key",
    }


# ── Geração programática (auth por API key) ───────────────────────────────────

@router.post("/generate", response_model=VideoResponse, summary="Gerar Short via API")
def api_generate(request: VideoRequest, api_user: dict = Depends(get_api_user)) -> VideoResponse:
    """Gera um Short vertical. Mesmo corpo de POST /video/generate."""
    from app.routes.video import generate_video
    return generate_video(request, current_user=api_user)


@router.post("/generate-longform", response_model=LongFormResponse, summary="Gerar vídeo longo via API")
def api_generate_longform(request: LongFormRequest, api_user: dict = Depends(get_api_user)) -> LongFormResponse:
    """Gera um vídeo longo 16:9 narrado (canal dark monetizável)."""
    from app.routes.video import generate_longform
    return generate_longform(request, current_user=api_user)
