"""
Autenticação por API Key (header X-API-Key) — para acesso programático B2B/white-label.

Resolve a chave → usuário dono, aplica rate limit por hora e atualiza uso.
Retorna um dict compatível com o usado pelas rotas (mesmo formato de current_user).
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from datetime import datetime

from fastapi import Header, HTTPException
from sqlalchemy import select

from app.database import get_db_ctx

# Rate limit em memória por chave (janela deslizante de 1h)
_hits: dict[str, deque] = defaultdict(deque)


async def get_api_user(x_api_key: str | None = Header(default=None)) -> dict:
    """
    Dependency FastAPI. Exige header `X-API-Key` válido.
    Retorna dict com id, email, role, _api_key_id, _brand_name.
    """
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key ausente. Envie o header X-API-Key.")

    from app.models.api_key import ApiKey
    from app.models.user_profile import UserProfile

    key_hash = ApiKey.hash_key(x_api_key.strip())

    async with get_db_ctx() as session:
        row = (await session.execute(
            select(ApiKey).where(ApiKey.key_hash == key_hash)
        )).scalar_one_or_none()

        if not row or not row.active:
            raise HTTPException(status_code=401, detail="API key inválida ou revogada.")

        # ── Rate limit por hora ───────────────────────────────────────────────
        now = time.time()
        window = _hits[row.id]
        while window and window[0] < now - 3600:
            window.popleft()
        if len(window) >= row.rate_limit_per_hour:
            raise HTTPException(
                status_code=429,
                detail=f"Limite de {row.rate_limit_per_hour} requisições/hora atingido para esta chave.",
            )
        window.append(now)

        # ── Atualiza uso ──────────────────────────────────────────────────────
        row.request_count += 1
        row.last_used_at = datetime.utcnow()
        user_id = row.user_id
        brand = row.brand_name
        api_key_id = row.id

        # Resolve usuário dono
        user = (await session.execute(
            select(UserProfile).where(UserProfile.id == user_id)
        )).scalar_one_or_none()
        await session.commit()

    if not user or user.status != "active":
        raise HTTPException(status_code=403, detail="Conta do dono da chave inativa.")

    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "_api_key_id": api_key_id,
        "_brand_name": brand,
        "_via_api_key": True,
    }
