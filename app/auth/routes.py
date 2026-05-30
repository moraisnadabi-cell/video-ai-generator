"""Authentication routes — Supabase OAuth (Google) with PKCE."""
from __future__ import annotations
import base64
import hashlib
import logging
import os
import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse, HTMLResponse
from app.auth.supabase_client import get_supabase

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

_COOKIE_MAX_AGE = 60 * 60 * 24 * 7  # 7 dias
_VERIFIER_MAX_AGE = 60 * 10          # 10 minutos


def _base_url() -> str:
    return os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")


def _is_https() -> bool:
    """Cookies com secure=True só funcionam em HTTPS. Em dev local (HTTP) usa False."""
    return _base_url().startswith("https")


def _pkce_pair() -> tuple[str, str]:
    """Returns (code_verifier, code_challenge) for PKCE S256."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")
    digest   = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge


@router.get("/login", include_in_schema=True, summary="Inicia login com Google via Supabase")
async def login(request: Request, next: str = "/"):
    """Redireciona o browser para o fluxo OAuth do Google via Supabase (PKCE)."""
    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    redirect_to  = f"{_base_url()}/auth/callback"

    verifier, challenge = _pkce_pair()

    params = urlencode({
        "provider":             "google",
        "redirect_to":          redirect_to,
        "code_challenge":       challenge,
        "code_challenge_method": "s256",
    })
    oauth_url = f"{supabase_url}/auth/v1/authorize?{params}"

    _https = _is_https()
    # Só salva next se for caminho interno válido
    _safe_next = next if next.startswith("/") and " " not in next else "/"

    response = RedirectResponse(url=oauth_url, status_code=302)
    response.set_cookie(
        key="pkce_verifier",
        value=verifier,
        max_age=_VERIFIER_MAX_AGE,
        httponly=True,
        secure=_https,
        samesite="lax",
    )
    if _safe_next != "/":
        response.set_cookie(
            key="login_next",
            value=_safe_next,
            max_age=_VERIFIER_MAX_AGE,
            httponly=True,
            secure=_https,
            samesite="lax",
        )
    return response


@router.get("/callback", include_in_schema=False)
async def callback(request: Request):
    """
    Supabase redireciona aqui após autenticação com Google.
    Troca o code por sessão via chamada direta ao endpoint PKCE do Supabase.
    Respeita o parâmetro ?next= para redirecionar de volta à página solicitada.
    """
    import httpx

    code          = request.query_params.get("code")
    code_verifier = request.cookies.get("pkce_verifier")
    # Guarda para onde redirecionar após login (padrão: página inicial)
    next_url      = request.cookies.get("login_next", "/")

    if not code:
        return HTMLResponse(_error_html("Código de autorização não recebido."), status_code=400)

    if not code_verifier:
        return HTMLResponse(_error_html("Sessão de autenticação expirada. Tente novamente."), status_code=400)

    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    anon_key     = os.getenv("SUPABASE_ANON_KEY", "")

    try:
        async with httpx.AsyncClient(http2=False) as client:
            resp = await client.post(
                f"{supabase_url}/auth/v1/token?grant_type=pkce",
                json={"auth_code": code, "code_verifier": code_verifier},
                headers={"apikey": anon_key, "Content-Type": "application/json"},
                timeout=15,
            )

        if resp.status_code != 200:
            detail = resp.json().get("error_description") or resp.json().get("msg") or resp.text
            logger.error("[Auth] Token exchange failed %s: %s", resp.status_code, detail)
            return HTMLResponse(_error_html(detail), status_code=400)

        data          = resp.json()
        access_token  = data["access_token"]
        refresh_token = data["refresh_token"]
        user_data     = data.get("user", {})

        logger.info("[Auth] Login bem-sucedido | user=%s email=%s",
                    user_data.get("id"), user_data.get("email"))

        # Upsert de perfil + audit — fire-and-forget
        try:
            _uid   = user_data.get("id", "")
            _email = user_data.get("email", "")
            _name  = (user_data.get("user_metadata") or {}).get("full_name", "")
            import os as _os
            _admin_set = {e.strip().lower() for e in _os.getenv("ADMIN_EMAIL","").split(",") if e.strip()}
            _role  = "admin" if _email.lower() in _admin_set else "user"

            from sqlalchemy import select as _sel
            from app.database import get_db_ctx as _ctx
            from app.models.user_profile import UserProfile as _UP
            from datetime import datetime as _dt

            async with _ctx() as _s:
                _r = await _s.execute(_sel(_UP).where(_UP.id == _uid))
                _p = _r.scalar_one_or_none()
                if _p is None:
                    _p = _UP(id=_uid, email=_email, name=_name or None,
                             role=_role, status="active",
                             created_at=_dt.utcnow(), last_seen=_dt.utcnow())
                    _s.add(_p)
                else:
                    _p.last_seen = _dt.utcnow()
                    # Só promove, nunca rebaixa automaticamente via callback
                    if _email.lower() in _admin_set and _p.role != "admin":
                        _p.role = "admin"
                await _s.commit()
                logger.info("[Auth] Perfil upsert OK | email=%s role=%s", _email, _p.role)
        except Exception as _upe:
            logger.warning("[Auth] Falha no upsert de perfil no callback: %s", _upe)

        try:
            from app.services.audit import log_action as _log
            await _log(
                "user_login",
                user_id=user_data.get("id"),
                user_email=user_data.get("email"),
                ip_address=request.client.host if request.client else None,
            )
        except Exception:
            pass

        _https = _is_https()
        # Sanitiza next_url: só permite caminhos relativos internos
        _safe_next = next_url if next_url.startswith("/") and " " not in next_url else "/"
        response = RedirectResponse(url=_safe_next, status_code=302)
        response.delete_cookie("pkce_verifier")
        response.delete_cookie("login_next")
        response.set_cookie(
            key="sb_access_token",
            value=access_token,
            max_age=_COOKIE_MAX_AGE,
            httponly=True,
            secure=_https,
            samesite="lax",
        )
        response.set_cookie(
            key="sb_refresh_token",
            value=refresh_token,
            max_age=_COOKIE_MAX_AGE * 4,
            httponly=True,
            secure=_https,
            samesite="lax",
        )
        return response

    except Exception as exc:
        logger.exception("[Auth] Callback error: %s", exc)
        return HTMLResponse(_error_html("Falha na autenticação. Tente novamente."), status_code=400)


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
            secure=_is_https(),
            samesite="lax",
        )
        return response
    except Exception as exc:
        logger.exception("[Auth] Refresh error: %s", exc)
        raise HTTPException(status_code=401, detail="Sessão expirada. Faça login novamente.")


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
