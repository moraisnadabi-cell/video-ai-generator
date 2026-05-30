"""
Video AI Generator — Ponto de entrada da aplicação FastAPI.
Inicializa o servidor, monta arquivos estáticos e registra as rotas.
"""
import asyncio
import logging
import os
import re
import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path

# Loop principal da aplicação — capturado no startup para uso em threads sync
_main_loop: asyncio.AbstractEventLoop | None = None

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.responses import JSONResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import collections

# Carrega o .env ANTES de qualquer import de serviço
load_dotenv()

# ── Sentry (monitoramento de erros em produção) ────────────────────────────────
if _sentry_dsn := os.getenv("SENTRY_DSN"):
    try:
        import sentry_sdk
        from sentry_sdk.integrations.starlette import StarletteIntegration
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        sentry_sdk.init(
            dsn=_sentry_dsn,
            environment=os.getenv("ENV", "development"),
            integrations=[StarletteIntegration(), FastApiIntegration()],
            traces_sample_rate=0.05,
            send_default_pii=False,
        )
    except ImportError:
        pass  # sentry-sdk não instalado em dev

# ── Configuração de logs ───────────────────────────────────────────────────────
from logging.handlers import RotatingFileHandler as _RotatingFileHandler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[
        logging.StreamHandler(),
        _RotatingFileHandler(
            "app.log", maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
        ),
    ],
)
logger = logging.getLogger(__name__)

# ── Caminhos base (sempre relativos a este arquivo, seguro em qualquer OS) ────
BASE_DIR = Path(__file__).parent          # pasta app/
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
OUTPUT_DIR = STATIC_DIR / "outputs"

LOGOS_DIR  = STATIC_DIR / "logos"
MUSIC_DIR  = STATIC_DIR / "music"

# Garante que os diretórios necessários existam ao iniciar
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
LOGOS_DIR.mkdir(parents=True, exist_ok=True)
MUSIC_DIR.mkdir(parents=True, exist_ok=True)

# ── Limpeza automática de vídeos antigos ──────────────────────────────────────
_VIDEO_MAX_AGE_DAYS = int(os.getenv("VIDEO_MAX_AGE_DAYS", "7"))
_CLEANUP_INTERVAL_S = 6 * 3600   # roda a cada 6h


def _cleanup_old_outputs() -> int:
    """Remove vídeos e arquivos associados mais antigos que VIDEO_MAX_AGE_DAYS."""
    cutoff = time.time() - _VIDEO_MAX_AGE_DAYS * 86400
    removed = 0
    for pattern in ("video_*.mp4", "audio_*.mp3", "bg_*.mp4",
                    "thumb_*.jpg", "meta_*.json", "*.srt",
                    "preview_*.mp4", "final_*.mp4", "intro_*.mp4", "outro_*.mp4"):
        for f in OUTPUT_DIR.glob(pattern):
            try:
                if f.stat().st_mtime < cutoff:
                    f.unlink()
                    removed += 1
            except Exception:
                pass
    if removed:
        logger.info(f"[cleanup] {removed} arquivo(s) antigos removidos de outputs/")
    return removed


async def _cleanup_loop():
    """Task assíncrona de limpeza periódica."""
    while True:
        await asyncio.sleep(_CLEANUP_INTERVAL_S)
        try:
            _cleanup_old_outputs()
        except Exception as e:
            logger.warning(f"[cleanup] Erro na limpeza periódica: {e}")


# ── Lifespan: código executado no startup/shutdown ────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    global _main_loop
    _main_loop = asyncio.get_event_loop()

    # ── Banco de dados ──────────────────────────────────────────────
    try:
        from app.database import init_db
        await init_db()
    except Exception as e:
        logger.error(f"[startup] DB init falhou (continuando): {e}")

    # ── Scheduler de analytics (Phase 1 Engine) ─────────────────────
    try:
        from app.services.analytics.scheduler import start as start_scheduler, stop as stop_scheduler
        start_scheduler()
    except Exception as e:
        logger.warning(f"[startup] Scheduler falhou (continuando): {e}")
        stop_scheduler = lambda: None  # noqa: E731

    # ── Diagnóstico de configuração OAuth ───────────────────────────
    try:
        from app.integrations.tiktok.config import log_oauth_config
        log_oauth_config()
    except Exception as e:
        logger.warning(f"[startup] TikTok config falhou (continuando): {e}")

    # ── Live Reaction System (Phase 8) ──────────────────────────────
    try:
        from app.services.realtime import live_reactions as _lr
        _lr.start()
    except Exception as e:
        logger.warning(f"[startup] LiveReactions falhou (continuando): {e}")
        class _lr:  # noqa: N801
            @staticmethod
            def stop(): pass

    # ── Execution Queue Engine (Phase 11) ────────────────────────────
    try:
        from app.services.operations import execution_queue as _eq
        _eq.start()
    except Exception as e:
        logger.warning(f"[startup] ExecutionQueue falhou (continuando): {e}")
        class _eq:  # noqa: N801
            @staticmethod
            def stop(): pass

    # ── Limpeza inicial de arquivos antigos ─────────────────────────────
    try:
        removed = _cleanup_old_outputs()
        logger.info(f"[startup] Limpeza inicial: {removed} arquivo(s) removidos")
    except Exception as e:
        logger.warning(f"[startup] Limpeza inicial falhou: {e}")

    # ── Task de limpeza periódica ────────────────────────────────────────
    _cleanup_task = asyncio.create_task(_cleanup_loop())

    free_mb = shutil.disk_usage(OUTPUT_DIR).free // (1024 * 1024)
    logger.info("=" * 60)
    logger.info("  Video AI Generator iniciado com sucesso!")
    logger.info(f"  Outputs em: {OUTPUT_DIR.resolve()}")
    logger.info(f"  Disco livre: {free_mb} MB | Limpeza a cada 6h (>{_VIDEO_MAX_AGE_DAYS}d)")
    logger.info("=" * 60)
    yield

    _cleanup_task.cancel()
    _lr.stop()
    _eq.stop()
    stop_scheduler()
    logger.info("Video AI Generator encerrado.")


# ── Instância principal do FastAPI ────────────────────────────────────────────
app = FastAPI(
    title="Video AI Generator",
    description=(
        "Plataforma de geração automática de vídeos verticais estilo "
        "TikTok / Instagram Reels / YouTube Shorts com IA."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────────────────────────
# allow_origins=["*"] + allow_credentials=True é proibido pelo W3C e cria vetor
# de CSRF. Em produção, defina ALLOWED_ORIGINS no .env com a(s) origem(ns) reais.
# Em dev local, cai no fallback ["http://localhost:8000", "http://127.0.0.1:8000"].
_raw_origins = os.getenv("ALLOWED_ORIGINS", "")
_ALLOWED_ORIGINS: list[str] = (
    [o.strip() for o in _raw_origins.split(",") if o.strip()]
    if _raw_origins
    else ["http://localhost:8000", "http://127.0.0.1:8000"]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
)

# ── Security Headers ─────────────────────────────────────────────────────────
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        if os.getenv("ENV", "development") == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        # CSP permissiva para o frontend existente; restrinja por rota conforme necessário
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "media-src 'self' blob:; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )
        return response


# ── Request size limiter ──────────────────────────────────────────────────────
_MAX_REQUEST_BODY_MB = int(os.getenv("MAX_REQUEST_BODY_MB", "25"))

class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > _MAX_REQUEST_BODY_MB * 1024 * 1024:
            return JSONResponse(
                status_code=413,
                content={"detail": f"Payload excede o limite de {_MAX_REQUEST_BODY_MB} MB."},
            )
        return await call_next(request)


app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestSizeLimitMiddleware)


# ── Rate Limiting por IP ──────────────────────────────────────────────────────
# Sliding-window in-memory, sem Redis. Suficiente para instância única.
# Cada entrada: {(ip, prefix): deque([timestamp, ...])}
_rl_lock    = time.monotonic  # usado só para leitura — deque é thread-safe
_rl_buckets: dict[tuple, collections.deque] = {}
_rl_lock_obj = __import__("threading").Lock()

# Formato: prefixo_da_rota → (max_requests, janela_em_segundos)
_RATE_LIMITS: dict[str, tuple[int, int]] = {
    "/video/generate":       (10,  3600),   # 10 gerações/hora por IP
    "/video/script":         (30,  3600),   # 30 roteiros/hora por IP
    "/video/scripts":        (15,  3600),   # 15 batch-scripts/hora
    "/video/improve-script": (30,  3600),   # 30 melhorias/hora
    "/video/upload-logo":    (20,  3600),   # 20 uploads/hora
    "/video/upload-music":   (20,  3600),   # 20 uploads/hora
    "/video/batch-start":    (5,   3600),   # 5 batches/hora
}


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        ip   = (request.client.host if request.client else "unknown")

        for prefix, (max_req, window) in _RATE_LIMITS.items():
            if path == prefix or path.startswith(prefix + "/"):
                key = (ip, prefix)
                now = time.time()
                with _rl_lock_obj:
                    dq = _rl_buckets.setdefault(key, collections.deque())
                    # Remove timestamps fora da janela
                    while dq and now - dq[0] > window:
                        dq.popleft()
                    if len(dq) >= max_req:
                        retry_after = int(window - (now - dq[0])) + 1
                        return JSONResponse(
                            status_code=429,
                            content={"detail": f"Muitas requisições. Tente novamente em {retry_after}s."},
                            headers={"Retry-After": str(retry_after)},
                        )
                    dq.append(now)
                break

        return await call_next(request)


app.add_middleware(RateLimitMiddleware)


# ── Arquivos estáticos ────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ── Templates Jinja2 ──────────────────────────────────────────────────────────
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# ── Rotas ─────────────────────────────────────────────────────────────────────
from app.routes import video as video_routes            # noqa: E402
from app.routes import social as social_routes          # noqa: E402
from app.routes import analytics as analytics_routes    # noqa: E402
from app.routes import intelligence as intelligence_routes      # noqa: E402
from app.routes import recommendations as recommendations_routes  # noqa: E402
from app.routes import adaptive as adaptive_routes                # noqa: E402
from app.routes import autonomous as autonomous_routes            # noqa: E402
from app.routes import execution as execution_routes              # noqa: E402
from app.routes import agents as agents_routes                    # noqa: E402
from app.routes import realtime as realtime_routes                # noqa: E402
from app.routes import predictive as predictive_routes            # noqa: E402
from app.routes import strategy as strategy_routes                # noqa: E402
from app.routes import operations as operations_routes            # noqa: E402
from app.routes import cognitive as cognitive_routes              # noqa: E402
from app.routes import evolution as evolution_routes              # noqa: E402
from app.routes import distributed as distributed_routes          # noqa: E402
from app.routes import infrastructure as infrastructure_routes    # noqa: E402
from app.routes import marketplace as marketplace_routes          # noqa: E402
from app.routes import negotiation as negotiation_routes          # noqa: E402
from app.routes import budget as budget_routes                    # noqa: E402
from app.routes import strategic_scoring as strategic_scoring_routes  # noqa: E402
from app.routes import hypothesis_routes                              # noqa: E402
from app.routes import experimentation_routes                         # noqa: E402
from app.routes import discovery_routes                               # noqa: E402
from app.routes import causal_analysis_routes                         # noqa: E402
from app.routes import recursive_optimization_routes                  # noqa: E402
from app.routes import world_model_routes                             # noqa: E402
from app.routes import business_intel_routes                          # noqa: E402
from app.routes import enterprise_routes                              # noqa: E402
from app.routes import global_mesh_routes                             # noqa: E402
from app.auth import routes as auth_routes                            # noqa: E402
from app.routes import admin as admin_routes                          # noqa: E402

app.include_router(auth_routes.router)
app.include_router(admin_routes.router)
app.include_router(video_routes.router, prefix="/video", tags=["video"])
app.include_router(social_routes.router)
app.include_router(analytics_routes.router)
app.include_router(intelligence_routes.router)
app.include_router(recommendations_routes.router)
app.include_router(adaptive_routes.router)
app.include_router(autonomous_routes.router)
app.include_router(execution_routes.router)
app.include_router(agents_routes.router)
app.include_router(realtime_routes.router)
app.include_router(predictive_routes.router)
app.include_router(strategy_routes.router)
app.include_router(operations_routes.router)
app.include_router(cognitive_routes.router)
app.include_router(evolution_routes.router)
app.include_router(distributed_routes.router)
app.include_router(infrastructure_routes.router)
app.include_router(marketplace_routes.router)
app.include_router(negotiation_routes.router)
app.include_router(budget_routes.router)
app.include_router(strategic_scoring_routes.router)
app.include_router(hypothesis_routes.router)
app.include_router(experimentation_routes.router)
app.include_router(discovery_routes.router)
app.include_router(causal_analysis_routes.router)
app.include_router(recursive_optimization_routes.router)
app.include_router(world_model_routes.router)
app.include_router(business_intel_routes.router)
app.include_router(enterprise_routes.router)
app.include_router(global_mesh_routes.router)


# ── Diagnóstico temporário da rota / ─────────────────────────────────────────
@app.get("/_diag", include_in_schema=False)
async def diag_index(request: Request):
    """Rota temporária de diagnóstico — remove após identificar o erro."""
    import traceback as _tb
    from fastapi.responses import PlainTextResponse
    info = [
        f"TEMPLATES_DIR: {TEMPLATES_DIR}",
        f"TEMPLATES_DIR exists: {TEMPLATES_DIR.exists()}",
        f"index.html exists: {(TEMPLATES_DIR / 'index.html').exists()}",
        f"STATIC_DIR: {STATIC_DIR}",
        f"STATIC_DIR exists: {STATIC_DIR.exists()}",
        f"ENV: {os.getenv('ENV', 'unset')}",
        f"BASE_DIR: {BASE_DIR}",
    ]
    try:
        templates.TemplateResponse(request, "index.html")
        info.append("TemplateResponse: OK")
    except Exception as e:
        info.append(f"TemplateResponse ERRO: {type(e).__name__}: {e}")
        info.append(_tb.format_exc()[-1000:])
    return PlainTextResponse("\n".join(info))


# ── Página inicial (frontend HTML) ────────────────────────────────────────────
@app.get("/", include_in_schema=False)
async def index(request: Request):
    response = templates.TemplateResponse(request, "index.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["tiktok-developers-site-verification"] = "m5TM1Jm7MXsEqmyPtED9WPl4vXby5Hfn"
    return response


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/stream/{filename}", include_in_schema=False)
async def stream_video(filename: str):
    """Serve o vídeo com Content-Disposition inline para reprodução no browser."""
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".mp4"):
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse("Inválido.", status_code=400)
    path = OUTPUT_DIR / filename
    if not path.exists():
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse("Não encontrado.", status_code=404)
    return FileResponse(
        path=str(path),
        media_type="video/mp4",
        headers={"Content-Disposition": f"inline; filename={filename}"},
    )


@app.get("/watch/{filename}", include_in_schema=False)
async def watch_video(request: Request, filename: str):
    """Página pública de visualização de um vídeo gerado."""
    from pathlib import Path as _Path
    import json as _json

    # Proteção contra path traversal
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".mp4"):
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse("Arquivo inválido.", status_code=400)

    output_dir = OUTPUT_DIR
    video_path = output_dir / filename
    logger.info(f"[watch] filename={filename!r} | exists={video_path.exists()}")
    if not video_path.exists():
        from fastapi.responses import HTMLResponse
        return HTMLResponse(content=f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Vídeo não encontrado</title>
<style>
  body{{font-family:sans-serif;background:#08080f;color:#e8e8f0;
    display:flex;flex-direction:column;align-items:center;
    justify-content:center;min-height:100vh;gap:16px;padding:20px;text-align:center;}}
  h2{{color:#FFD700;font-size:22px;}}
  p{{color:#7070a0;font-size:14px;}}
  a{{display:inline-block;margin-top:12px;padding:12px 28px;
    background:linear-gradient(135deg,#FFD700,#FF6B35);color:#000;
    font-weight:700;border-radius:10px;text-decoration:none;}}
</style></head>
<body>
  <div style="font-size:48px">🎬</div>
  <h2>Vídeo não encontrado</h2>
  <p>O arquivo <code>{filename}</code> não existe mais no servidor.<br>
     Pode ter sido apagado ou a geração falhou.</p>
  <a href="/">Gerar novo vídeo</a>
  &nbsp;
  <a href="/video/gallery" style="background:rgba(255,255,255,.1);color:#e8e8f0;">Ver galeria</a>
</body></html>""", status_code=404)

    # Carrega metadados
    stem  = video_path.stem
    parts = stem.split("_")   # video_{id}_{ts}
    meta  = {}
    if len(parts) == 3:
        mp = output_dir / f"meta_{parts[1]}_{parts[2]}.json"
        if mp.exists():
            try:
                meta = _json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                pass

    thumb_name = f"thumb_{stem}.jpg"
    thumb_url  = f"/static/outputs/{thumb_name}" if (output_dir / thumb_name).exists() else None

    response = templates.TemplateResponse(request, "watch.html", context={
        "filename":     filename,
        "video_url":    f"/static/outputs/{filename}",
        "download_url": f"/video/download/{filename}",
        "thumb_url":    thumb_url,
        "topic":        meta.get("topic", filename),
        "style":        meta.get("style", ""),
        "duration":     meta.get("duration", ""),
    })
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@app.get("/batch", include_in_schema=False)
async def batch_page(request: Request):
    response = templates.TemplateResponse(request, "batch.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@app.get("/admin", include_in_schema=False)
async def admin_page(request: Request):
    """Painel administrativo. Auth e verificação de role tratados pelo JS do template."""
    response = templates.TemplateResponse(request, "admin.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@app.get("/dashboard", include_in_schema=False)
async def dashboard(request: Request):
    response = templates.TemplateResponse(request, "dashboard.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@app.get("/privacy", include_in_schema=False)
async def privacy(request: Request):
    response = templates.TemplateResponse(request, "privacy.html")
    response.headers["Cache-Control"] = "public, max-age=3600"
    return response


@app.get("/terms", include_in_schema=False)
async def terms(request: Request):
    response = templates.TemplateResponse(request, "terms.html")
    response.headers["Cache-Control"] = "public, max-age=3600"
    return response


@app.get("/tiktokm5TM1Jm7MXsEqmyPtED9WPl4vXby5Hfn.txt", include_in_schema=False)
@app.get("/tiktokm5TM1Jm7MXsEqmyPtED9WPl4vXby5Hfn", include_in_schema=False)
async def tiktok_domain_verify():
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse("tiktok-developers-site-verification=m5TM1Jm7MXsEqmyPtED9WPl4vXby5Hfn")


@app.get("/health", tags=["sistema"])
async def health():
    from app.routes.video import _video_semaphore, _MAX_CONCURRENT
    disk = shutil.disk_usage(OUTPUT_DIR)
    free_mb = disk.free // (1024 * 1024)
    total_videos = len(list(OUTPUT_DIR.glob("video_*.mp4")))

    # Semaphore não expõe o valor diretamente em Python — simulamos via acquire(blocking=False)
    slot_available = _video_semaphore.acquire(blocking=False)
    if slot_available:
        _video_semaphore.release()

    return {
        "status": "ok",
        "service": "Video AI Generator",
        "version": "1.0.0",
        "disk_free_mb": free_mb,
        "disk_ok": free_mb >= 400,
        "videos_stored": total_videos,
        "generation_slot_available": slot_available,
        "max_concurrent_videos": _MAX_CONCURRENT,
    }


# ── Diagnóstico de auth/admin (remover após configurar) ──────────────────────
@app.get("/_admin_diag", include_in_schema=False)
async def admin_diag(request: Request):
    """Endpoint temporário de diagnóstico — mostra email/role do usuário logado."""
    import traceback as _tb
    result: dict = {}
    token = request.cookies.get("sb_access_token")
    result["has_token"] = bool(token)
    if not token:
        result["error"] = "Nenhum cookie sb_access_token encontrado. Faça login primeiro."
        return result
    try:
        from app.auth.supabase_client import get_supabase
        sb = get_supabase()
        resp = sb.auth.get_user(token)
        if resp and resp.user:
            u = resp.user
            result["supabase_id"]    = u.id
            result["supabase_email"] = u.email
            result["supabase_meta"]  = u.user_metadata
        else:
            result["supabase_error"] = "get_user retornou sem usuário"
            return result
    except Exception as e:
        result["supabase_error"] = f"{type(e).__name__}: {e}"
        return result

    import os
    result["ADMIN_EMAIL_env"] = os.getenv("ADMIN_EMAIL", "(não definido)")
    result["email_is_admin"] = (u.email or "").lower() in {
        x.strip().lower() for x in os.getenv("ADMIN_EMAIL", "").split(",") if x.strip()
    }

    try:
        from sqlalchemy import select, text
        from app.database import get_db_ctx
        from app.models.user_profile import UserProfile
        async with get_db_ctx() as session:
            r = await session.execute(select(UserProfile).where(UserProfile.id == u.id))
            profile = r.scalar_one_or_none()
            if profile:
                result["db_profile"] = {"role": profile.role, "status": profile.status, "email": profile.email}
            else:
                result["db_profile"] = None
                # Tenta inserir agora para ver o erro
                try:
                    from datetime import datetime as _dt
                    role = "admin" if result["email_is_admin"] else "user"
                    p = UserProfile(
                        id=u.id, email=u.email or "", name="test", role=role,
                        status="active", created_at=_dt.utcnow(), last_seen=_dt.utcnow()
                    )
                    session.add(p)
                    await session.commit()
                    result["insert_test"] = "SUCESSO - perfil criado"
                    result["insert_role"] = role
                except Exception as ie:
                    result["insert_test"] = f"FALHOU: {type(ie).__name__}: {ie}"
                    result["insert_traceback"] = _tb.format_exc()[-500:]
    except Exception as e:
        result["db_error"] = f"{type(e).__name__}: {e}"

    return result


# ── Handler global de exceções não tratadas ──────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    # Loga com stack trace internamente, mas nunca expõe detalhes ao cliente
    # para não vazar paths, nomes de variáveis ou mensagens de API externas.
    logger.exception("Erro não tratado em %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erro interno do servidor. Tente novamente em instantes."},
    )
