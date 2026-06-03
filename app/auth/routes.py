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

_COOKIE_MAX_AGE  = 60 * 60 * 24 * 7  # 7 dias
_VERIFIER_MAX_AGE = 60 * 10           # 10 minutos

# ── Armazenamento server-side do PKCE verifier ────────────────────────────────
# Elimina dependência de cookie para o verifier — resolve problema de Chrome
# descartando cookie no redirect cross-site do Google OAuth.
# Dict: state -> (verifier, next_url, expires_at)
import time as _time
_pkce_store: dict[str, tuple[str, str, float]] = {}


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
    """
    Página HTML intermediária que:
    1. Grava o PKCE verifier em localStorage (sobrevive ao redirect cross-site)
    2. Faz o redirect para o Supabase OAuth via JavaScript
    3. No callback, lê o verifier via endpoint /auth/pkce-verifier
    """
    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    redirect_to  = f"{_base_url()}/auth/callback"
    verifier, challenge = _pkce_pair()
    _safe_next = next if next.startswith("/") and " " not in next else "/"

    # Guarda no store server-side também (fallback)
    token = secrets.token_urlsafe(16)
    _pkce_store[token] = (verifier, _safe_next, _time.time() + _VERIFIER_MAX_AGE)
    now = _time.time()
    for k in [k for k, v in list(_pkce_store.items()) if v[2] < now]:
        _pkce_store.pop(k, None)

    params = urlencode({
        "provider":              "google",
        "redirect_to":           redirect_to,
        "code_challenge":        challenge,
        "code_challenge_method": "s256",
        # Força o Google a SEMPRE mostrar o seletor de contas, em vez de reusar
        # silenciosamente a sessão já ativa no navegador (senão troca de conta falha).
        "prompt":                "select_account",
    })
    oauth_url = f"{supabase_url}/auth/v1/authorize?{params}"

    # Página HTML que salva o verifier no sessionStorage e redireciona
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8">
<title>Entrando...</title></head>
<body>
<script>
  sessionStorage.setItem('pkce_verifier', {verifier!r});
  sessionStorage.setItem('pkce_token', {token!r});
  sessionStorage.setItem('login_next', {_safe_next!r});
  window.location.href = {oauth_url!r};
</script>
<p>Redirecionando para o Google...</p>
</body></html>"""
    return HTMLResponse(content=html)


@router.get("/callback", include_in_schema=False)
async def callback(request: Request):
    """
    Supabase redireciona aqui após autenticação com Google.
    Troca o code por sessão via chamada direta ao endpoint PKCE do Supabase.
    Respeita o parâmetro ?next= para redirecionar de volta à página solicitada.
    """
    import httpx

    code = request.query_params.get("code")
    if not code:
        return HTMLResponse(_error_html("Código de autorização não recebido."), status_code=400)

    # O verifier está no sessionStorage do browser.
    # Servimos uma página HTML que lê o sessionStorage e manda via POST para /auth/exchange.
    exchange_url = f"{_base_url()}/auth/exchange"
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Autenticando...</title></head>
<body>
<script>
  const verifier = sessionStorage.getItem('pkce_verifier');
  const token    = sessionStorage.getItem('pkce_token');
  const nextUrl  = sessionStorage.getItem('login_next') || '/';
  if (!verifier) {{
    document.body.innerHTML = '<p style="color:red">Sessão expirada. <a href="/auth/login">Tente novamente</a></p>';
  }} else {{
    fetch({exchange_url!r}, {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{code: {code!r}, verifier, token, next_url: nextUrl}})
    }})
    .then(r => r.json())
    .then(d => {{
      if (d.ok) {{
        sessionStorage.removeItem('pkce_verifier');
        sessionStorage.removeItem('pkce_token');
        sessionStorage.removeItem('login_next');
        window.location.href = d.next_url || '/';
      }} else {{
        document.body.innerHTML = '<p style="color:red">Erro: ' + (d.detail || 'Falha no login') + '. <a href="/auth/login">Tente novamente</a></p>';
      }}
    }})
    .catch(e => {{
      document.body.innerHTML = '<p style="color:red">Erro de rede. <a href="/auth/login">Tente novamente</a></p>';
    }});
  }}
</script>
<p>Finalizando autenticação...</p>
</body></html>"""
    return HTMLResponse(content=html)


@router.post("/exchange", include_in_schema=False)
async def exchange(request: Request):
    """Recebe code + verifier do browser e troca por sessão Supabase."""
    import httpx, json as _json

    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "detail": "Body inválido"}, status_code=400)

    code      = body.get("code", "")
    verifier  = body.get("verifier", "")
    token     = body.get("token", "")
    next_url  = body.get("next_url", "/")

    if not code or not verifier:
        return JSONResponse({"ok": False, "detail": "Parâmetros ausentes"}, status_code=400)

    # Valida token no store (segurança extra — garante que o verifier veio do nosso login)
    entry = _pkce_store.pop(token, None)
    if entry and verifier != entry[0]:
        return JSONResponse({"ok": False, "detail": "Verifier inválido"}, status_code=400)

    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    anon_key     = os.getenv("SUPABASE_ANON_KEY", "")

    try:
        import httpx as _httpx
        async with _httpx.AsyncClient(http2=False) as client:
            resp = await client.post(
                f"{supabase_url}/auth/v1/token?grant_type=pkce",
                json={"auth_code": code, "code_verifier": verifier},
                headers={"apikey": anon_key, "Content-Type": "application/json"},
                timeout=15,
            )

        if resp.status_code != 200:
            detail = resp.json().get("error_description") or resp.json().get("msg") or resp.text
            logger.error("[Auth] Token exchange failed %s: %s", resp.status_code, detail)
            return JSONResponse({"ok": False, "detail": detail}, status_code=400)

        data          = resp.json()
        access_token  = data["access_token"]
        refresh_token = data["refresh_token"]
        user_data     = data.get("user", {})
        logger.info("[Auth] Login OK | user=%s", user_data.get("email"))

        # ── Controle de acesso por convite (allowlist) ────────────────────────
        # E-mail fora da lista: NÃO cria perfil, NÃO seta cookie. Acesso negado.
        from app.auth.access_control import is_email_allowed
        if not await is_email_allowed(user_data.get("email", "")):
            logger.info("[Auth] Acesso negado (não convidado): %s", user_data.get("email"))
            return JSONResponse({
                "ok": False,
                "detail": "Acesso restrito a convidados. Esta plataforma está em acesso por convite — solicite acesso ao administrador.",
            }, status_code=403)

        # Upsert de perfil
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
                    if _email.lower() in _admin_set and _p.role != "admin":
                        _p.role = "admin"
                await _s.commit()
        except Exception as _upe:
            logger.warning("[Auth] Upsert falhou: %s", _upe)

        try:
            from app.services.audit import log_action as _log
            await _log("user_login", user_id=user_data.get("id"),
                       user_email=user_data.get("email"),
                       ip_address=request.client.host if request.client else None)
        except Exception:
            pass

        _https = _is_https()
        _safe_next = next_url if next_url.startswith("/") and " " not in next_url else "/"

        # Retorna os tokens como JSON — o browser vai setar como cookies via Set-Cookie
        # usando a resposta do fetch e depois redirecionar
        from fastapi.responses import Response as _Resp
        resp_out = JSONResponse({"ok": True, "next_url": _safe_next})
        resp_out.set_cookie("sb_access_token",  access_token,  max_age=_COOKIE_MAX_AGE,     httponly=True, secure=_https, samesite="lax")
        resp_out.set_cookie("sb_refresh_token", refresh_token, max_age=_COOKIE_MAX_AGE * 4, httponly=True, secure=_https, samesite="lax")
        return resp_out

    except Exception as exc:
        logger.exception("[Auth] Exchange error: %s", exc)
        return JSONResponse({"ok": False, "detail": "Falha na autenticação. Tente novamente."}, status_code=500)


@router.get("/me", summary="Retorna dados do usuário autenticado")
async def me(request: Request):
    """Retorna o usuário atual via cookie ou header Authorization."""
    from app.auth.dependencies import get_current_user
    user = await get_current_user(request, None, None)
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
