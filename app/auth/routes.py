"""Authentication routes — Supabase OAuth (Google)."""
from __future__ import annotations
import os
import logging
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse, HTMLResponse
from app.auth.supabase_client import get_supabase

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

_COOKIE_MAX_AGE = 60 * 60 * 24 * 7  # 7 dias


def _base_url() -> str:
    return os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")


@router.get("/debug-url", include_in_schema=False)
async def debug_url():
    """Mostra as URLs que seriam usadas no login — remover em produção."""
    supabase_url = os.getenv("SUPABASE_URL", "MISSING")
    base         = _base_url()
    redirect_to  = f"{base}/auth/callback"
    from urllib.parse import urlencode
    params    = urlencode({"provider": "google", "redirect_to": redirect_to})
    oauth_url = f"{supabase_url.rstrip('/')}/auth/v1/authorize?{params}"
    return {
        "SUPABASE_URL": supabase_url,
        "BASE_URL": base,
        "redirect_to": redirect_to,
        "oauth_url": oauth_url,
    }


@router.get("/login", include_in_schema=True, summary="Inicia login com Google via Supabase")
async def login():
    """Redireciona o browser para o fluxo OAuth do Google via Supabase."""
    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    redirect_to  = f"{_base_url()}/auth/callback"
    from urllib.parse import urlencode
    params = urlencode({"provider": "google", "redirect_to": redirect_to})
    oauth_url = f"{supabase_url}/auth/v1/authorize?{params}"
    return RedirectResponse(url=oauth_url, status_code=302)


@router.get("/callback", include_in_schema=False)
async def callback(request: Request):
    """
    Supabase redireciona aqui após autenticação com Google.
    Troca o code por sessão e salva token em cookie seguro.
    """
    code = request.query_params.get("code")
    if not code:
        return HTMLResponse(_error_html("Código de autorização não recebido."), status_code=400)

    try:
        sb = get_supabase()
        session = sb.auth.exchange_code_for_session({"auth_code": code})
        access_token  = session.session.access_token
        refresh_token = session.session.refresh_token
        user          = session.user

        logger.info("[Auth] Login bem-sucedido | user=%s email=%s", user.id, user.email)

        response = RedirectResponse(url="/", status_code=302)
        response.set_cookie(
            key="sb_access_token",
            value=access_token,
            max_age=_COOKIE_MAX_AGE,
            httponly=True,
            secure=True,
            samesite="lax",
        )
        response.set_cookie(
            key="sb_refresh_token",
            value=refresh_token,
            max_age=_COOKIE_MAX_AGE * 4,
            httponly=True,
            secure=True,
            samesite="lax",
        )
        return response

    except Exception as exc:
        logger.exception("[Auth] Callback error: %s", exc)
        return HTMLResponse(_error_html(str(exc)), status_code=400)


@router.get("/me", summary="Retorna dados do usuário autenticado")
async def me(request: Request):
    """Retorna o usuário atual via cookie ou header Authorization."""
    from app.auth.dependencies import get_current_user
    user = await get_current_user(request, None)
    return user


@router.post("/logout", summary="Encerra a sessão")
async def logout():
    response = JSONResponse({"status": "logged_out"})
    response.delete_cookie("sb_access_token")
    response.delete_cookie("sb_refresh_token")
    return response


@router.get("/refresh", include_in_schema=False)
async def refresh(request: Request):
    """Renova o access token usando o refresh token do cookie."""
    refresh_token = request.cookies.get("sb_refresh_token")
    if not refresh_token:
        raise HTTPException(status_code=401, detail="No refresh token")

    try:
        sb = get_supabase()
        session = sb.auth.refresh_session(refresh_token)
        response = JSONResponse({"status": "refreshed"})
        response.set_cookie(
            key="sb_access_token",
            value=session.session.access_token,
            max_age=_COOKIE_MAX_AGE,
            httponly=True,
            secure=True,
            samesite="lax",
        )
        return response
    except Exception as exc:
        raise HTTPException(status_code=401, detail=str(exc))


def _error_html(detail: str) -> str:
    safe = detail.replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="UTF-8"/>
<title>Erro de autenticação</title>
<style>
  body{{font-family:sans-serif;background:#08080f;color:#e8e8f0;
    display:flex;align-items:center;justify-content:center;min-height:100vh}}
  .card{{background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.1);
    border-radius:20px;padding:48px 36px;max-width:420px;text-align:center}}
  h2{{color:#ff5555}}p{{color:#7070a0;font-size:14px;margin:12px 0 24px}}
  a{{padding:12px 28px;background:linear-gradient(135deg,#FFD700,#FF6B35);
    color:#000;font-weight:700;border-radius:10px;text-decoration:none}}
</style></head>
<body><div class="card">
  <h2>Erro de autenticação</h2>
  <p>{safe}</p>
  <a href="/auth/login">Tentar novamente</a>
</div></body></html>"""
