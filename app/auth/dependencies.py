"""FastAPI dependencies for authentication + RBAC."""
from __future__ import annotations
import logging
import os
from datetime import datetime

from fastapi import Request, HTTPException, Depends, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.auth.supabase_client import get_supabase

_bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)

# Cookies de sessão (espelha app/auth/routes.py)
_COOKIE_MAX_AGE = 60 * 60 * 24 * 7  # 7 dias


def _is_https() -> bool:
    return os.getenv("BASE_URL", "http://localhost:8000").rstrip("/").startswith("https")

# Emails que recebem role "admin" automaticamente (pode ser lista separada por vírgula)
_ADMIN_EMAILS: set[str] = {
    e.strip().lower()
    for e in os.getenv("ADMIN_EMAIL", "").split(",")
    if e.strip()
}


async def _upsert_user_profile(
    user_id: str, email: str, name: str, avatar: str
) -> tuple[str, str]:
    """
    Cria ou atualiza UserProfile no banco. Retorna (role, status).
    Nunca lança exceção — em caso de falha retorna ("user", "active").
    """
    try:
        from sqlalchemy import select
        from app.database import get_db_ctx
        from app.models.user_profile import UserProfile

        async with get_db_ctx() as session:
            result = await session.execute(
                select(UserProfile).where(UserProfile.id == user_id)
            )
            profile = result.scalar_one_or_none()

            if profile is None:
                profile = UserProfile(
                    id=user_id,
                    email=email,
                    name=name or None,
                    avatar_url=avatar or None,
                    role="user",          # role não é guardado aqui — vem do ADMIN_EMAIL
                    status="active",
                    created_at=datetime.utcnow(),
                    last_seen=datetime.utcnow(),
                )
                session.add(profile)
            else:
                profile.last_seen = datetime.utcnow()
                if name:
                    profile.name = name
                if avatar:
                    profile.avatar_url = avatar
                # NÃO toca em role — o role vem exclusivamente do ADMIN_EMAIL

            await session.commit()
            return profile.role, profile.status

    except Exception as exc:
        logger.warning("[auth] Falha ao fazer upsert de perfil (%s): %s", user_id, exc)
        return "user", "active"


async def get_current_user(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    """
    Valida o JWT Supabase via Authorization header ou cookie de sessão.
    Se o access token estiver expirado, tenta renovar automaticamente com o
    sb_refresh_token do cookie e grava cookies novos na resposta.
    Retorna dict com id, email, name, avatar, role.
    Lança 401 se não autenticado, 403 se conta suspensa.
    """
    token: str | None = None

    if credentials:
        token = credentials.credentials

    if not token:
        token = request.cookies.get("sb_access_token")

    refresh_cookie = request.cookies.get("sb_refresh_token")

    if not token and not refresh_cookie:
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        sb = get_supabase()

        # 1. Tenta validar o access token atual
        user = None
        if token:
            try:
                resp = sb.auth.get_user(token)
                user = resp.user if resp else None
            except Exception:
                user = None

        # 2. Access token ausente/expirado → tenta renovar via refresh token
        if user is None and refresh_cookie:
            try:
                session = sb.auth.refresh_session(refresh_cookie)
                if session and session.session:
                    new_access = session.session.access_token
                    user = session.user
                    if user is None and new_access:
                        r2 = sb.auth.get_user(new_access)
                        user = r2.user if r2 else None
                    if user is not None and response is not None:
                        _https = _is_https()
                        response.set_cookie(
                            "sb_access_token", new_access,
                            max_age=_COOKIE_MAX_AGE, httponly=True,
                            secure=_https, samesite="lax",
                        )
                        if session.session.refresh_token:
                            response.set_cookie(
                                "sb_refresh_token", session.session.refresh_token,
                                max_age=_COOKIE_MAX_AGE * 4, httponly=True,
                                secure=_https, samesite="lax",
                            )
                        logger.info("[auth] Sessão renovada automaticamente via refresh token")
            except Exception as exc:
                logger.info("[auth] Auto-refresh falhou: %s", exc)
                user = None

        if user is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        user_id = user.id
        email = user.email or ""
        name = (user.user_metadata or {}).get("full_name", "")
        avatar = (user.user_metadata or {}).get("avatar_url", "")

        # Role é determinado EXCLUSIVAMENTE pelo ADMIN_EMAIL
        # O banco guarda status (suspended) e last_seen, não define role
        role = "admin" if email.lower() in _ADMIN_EMAILS else "user"

        # Atualiza perfil no banco (last_seen, status) — não altera role
        status = "active"
        try:
            _, status = await _upsert_user_profile(user_id, email, name, avatar)
        except Exception:
            pass

        if status == "suspended":
            raise HTTPException(
                status_code=403,
                detail="Conta suspensa. Entre em contato com o suporte.",
            )

        return {
            "id": user_id,
            "email": email,
            "name": name,
            "avatar": avatar,
            "role": role,
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


async def get_optional_user(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict | None:
    """Igual ao get_current_user mas retorna None em vez de lançar 401."""
    try:
        return await get_current_user(request, response, credentials)
    except HTTPException:
        return None
