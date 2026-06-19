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

# Landing 3D (Next.js export estático). Mesmo caminho relativo local e no
# container Docker (lá o `out/` é copiado para /app/landing/out pelo build).
# Se ausente (ex.: rodar sem buildar a landing), cai na landing.html antiga.
LANDING_DIST = BASE_DIR.parent / "landing" / "out"
LANDING_INDEX = LANDING_DIST / "index.html"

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


async def _hf_warmup_loop():
    """
    Aquece o HF Space para o cold start do XTTS (~7min em CPU) não cair no 1º vídeo.

    O modelo XTTS é lazy-loaded (só na 1ª inferência). Estratégia:
      • Startup: uma INFERÊNCIA real ("Olá.") — carrega o modelo enquanto nenhum
        usuário está esperando. Fica em cache enquanto o container do Space viver.
      • Keep-alive (a cada HF_KEEPALIVE_MINUTES, default 20): um GET leve mantém o
        container acordado → o modelo continua em cache → vídeos saem rápidos.
        GET (não inferência) evita competir pelo único worker do Space gratuito.
    """
    from app.services.tts import warmup_hf_space, warmup_hf_space_inference

    loop = asyncio.get_event_loop()
    try:
        # Inferência real no startup: paga o load do modelo aqui, sem usuário esperando.
        await loop.run_in_executor(None, warmup_hf_space_inference)
    except Exception as e:
        logger.info(f"[startup] HF warm-up inicial falhou (continuando): {e}")

    # Keep-alive LIGADO por padrão (20min): GET leve mantém o container vivo, então
    # o modelo já carregado continua em cache. HF_KEEPALIVE_MINUTES=0 desliga.
    keepalive_min = int(os.getenv("HF_KEEPALIVE_MINUTES", "20") or 20)
    if keepalive_min <= 0:
        return  # keep-alive explicitamente desligado
    while True:
        await asyncio.sleep(keepalive_min * 60)
        try:
            await loop.run_in_executor(None, warmup_hf_space)
        except Exception:
            pass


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

    # ── Migração: importa meta_*.json do disco para a tabela videos ──────────
    try:
        from app.database import get_db_ctx
        from app.services.video_store import import_disk_meta
        async with get_db_ctx() as _db:
            _n = await import_disk_meta(_db)
        if _n:
            logger.info(f"[startup] video_store: {_n} meta(s) importados para o DB")
    except Exception as e:
        logger.warning(f"[startup] import de metas falhou (continuando): {e}")

    # ── Scheduler de analytics (Phase 1 Engine) ─────────────────────
    try:
        from app.services.analytics.scheduler import start as start_scheduler, stop as stop_scheduler
        start_scheduler()
    except Exception as e:
        logger.warning(f"[startup] Scheduler falhou (continuando): {e}")
        stop_scheduler = lambda: None  # noqa: E731

    # ── Scheduler do Channel Factory (produção em série) ─────────────
    try:
        from app.services.channel_factory.scheduler import start as start_factory, stop as stop_factory
        start_factory()
    except Exception as e:
        logger.warning(f"[startup] Factory scheduler falhou (continuando): {e}")
        stop_factory = lambda: None  # noqa: E731

    # ── Diagnóstico de configuração OAuth ───────────────────────────
    try:
        from app.integrations.tiktok.config import log_oauth_config
        log_oauth_config()
    except Exception as e:
        logger.warning(f"[startup] TikTok config falhou (continuando): {e}")

    # ── Limpeza inicial de arquivos antigos ─────────────────────────────
    try:
        removed = _cleanup_old_outputs()
        logger.info(f"[startup] Limpeza inicial: {removed} arquivo(s) removidos")
    except Exception as e:
        logger.warning(f"[startup] Limpeza inicial falhou: {e}")

    # ── Task de limpeza periódica ────────────────────────────────────────
    _cleanup_task = asyncio.create_task(_cleanup_loop())

    # ── Warm-up do HF Space (evita cold start no primeiro vídeo) ──────────
    # Só faz sentido se o Space está configurado e o modo de voz pode ser LOCAL.
    _hf_task = None
    if os.getenv("HF_SPACE_URL") and os.getenv("VOICE_MODE", "").strip().upper() != "API":
        _hf_task = asyncio.create_task(_hf_warmup_loop())

    free_mb = shutil.disk_usage(OUTPUT_DIR).free // (1024 * 1024)
    logger.info("=" * 60)
    logger.info("  Video AI Generator iniciado com sucesso!")
    logger.info(f"  Outputs em: {OUTPUT_DIR.resolve()}")
    logger.info(f"  Disco livre: {free_mb} MB | Limpeza a cada 6h (>{_VIDEO_MAX_AGE_DAYS}d)")
    logger.info("=" * 60)
    yield

    _cleanup_task.cancel()
    if _hf_task is not None:
        _hf_task.cancel()
    stop_scheduler()
    stop_factory()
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
        # microphone=(self): a nota de voz do documentário grava no próprio site;
        # microphone=() bloquearia ANTES do prompt do navegador (sem cadeado, sem lista).
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(self), camera=()"
        # HSTS sempre que a requisição for HTTPS (Railway encaminha x-forwarded-proto)
        # ou em ENV=production — não depende mais só da variável de ambiente.
        _https = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"
            or os.getenv("ENV", "development") == "production"
        )
        if _https:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        # CSP permissiva para o frontend existente; restrinja por rota conforme necessário
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob: https:; "
            "media-src 'self' blob: https:; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )
        return response


# ── Request size limiter ──────────────────────────────────────────────────────
_MAX_REQUEST_BODY_MB = int(os.getenv("MAX_REQUEST_BODY_MB", "25"))
# Rotas de upload de mídia (fotos/vídeos) precisam de bem mais que 25 MB.
_MAX_UPLOAD_BODY_MB = int(os.getenv("MAX_UPLOAD_BODY_MB", "600"))
_UPLOAD_PATHS = ("/documentary/generate", "/documentary/analyze", "/reel/generate")

class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            limit_mb = _MAX_UPLOAD_BODY_MB if request.url.path in _UPLOAD_PATHS else _MAX_REQUEST_BODY_MB
            if int(content_length) > limit_mb * 1024 * 1024:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Payload excede o limite de {limit_mb} MB."},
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

# Chunks JS/CSS da landing 3D (hash imutável → cache longo). Só monta se o
# export existir, pra não quebrar quando a landing não foi buildada.
if (LANDING_DIST / "_next").is_dir():
    app.mount("/_next", StaticFiles(directory=str(LANDING_DIST / "_next")), name="landing_next")

# ── Templates Jinja2 ──────────────────────────────────────────────────────────
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# ── Rotas ─────────────────────────────────────────────────────────────────────
from app.routes import video as video_routes            # noqa: E402
from app.routes import social as social_routes          # noqa: E402
from app.routes import analytics as analytics_routes    # noqa: E402
from app.routes import intelligence as intelligence_routes      # noqa: E402
from app.routes import recommendations as recommendations_routes  # noqa: E402
from app.routes import adaptive as adaptive_routes                # noqa: E402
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
# API pública v1 — white-label B2B (auth por X-API-Key)
from app.routes import api_public as api_public_routes   # noqa: E402
app.include_router(api_public_routes.router)

# Channel Factory — produção em série automatizada
from app.routes import factory as factory_routes         # noqa: E402
app.include_router(factory_routes.router)

# Monetização, onboarding, channel intelligence e pipeline autônomo
# (routers cujas PÁGINAS já eram servidas, mas as APIs não estavam registradas)
from app.routes import billing as billing_routes              # noqa: E402
from app.routes import onboarding as onboarding_routes        # noqa: E402
from app.routes import channel_intel as channel_intel_routes  # noqa: E402
from app.routes import pipeline as pipeline_routes            # noqa: E402
from app.routes import documentary as documentary_routes      # noqa: E402
from app.routes import reel as reel_routes                    # noqa: E402
app.include_router(billing_routes.router)
app.include_router(onboarding_routes.router)
app.include_router(channel_intel_routes.router)
app.include_router(pipeline_routes.router)
app.include_router(documentary_routes.router)
app.include_router(reel_routes.router)


# ── Landing pública (raiz) ─────────────────────────────────────────────────────
@app.get("/", include_in_schema=False)
async def index(request: Request):
    """Página de marketing pública. Usuário já autenticado vai direto ao app."""
    from app.auth.dependencies import get_optional_user
    user = await get_optional_user(request, None, None)
    if user is not None:
        return RedirectResponse(url="/app", status_code=302)

    # Landing 3D (Next export). Fallback pra landing.html se não foi buildada.
    if LANDING_INDEX.is_file():
        response = FileResponse(str(LANDING_INDEX), media_type="text/html")
    else:
        response = templates.TemplateResponse(request, "landing.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["tiktok-developers-site-verification"] = "m5TM1Jm7MXsEqmyPtED9WPl4vXby5Hfn"
    return response


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Favicon da landing 3D (referenciado pelo index.html exportado)."""
    ico = LANDING_DIST / "favicon.ico"
    if ico.is_file():
        return FileResponse(str(ico), media_type="image/x-icon")
    return JSONResponse(status_code=404, content={"detail": "not found"})


@app.get("/opengraph-image", include_in_schema=False)
async def opengraph_image():
    """Imagem de compartilhamento (og:image) gerada no build da landing.
    Crawlers de WhatsApp/X/LinkedIn buscam esta URL absoluta."""
    png = LANDING_DIST / "opengraph-image"
    if png.is_file():
        return FileResponse(str(png), media_type="image/png")
    return JSONResponse(status_code=404, content={"detail": "not found"})


# ── Studio do gerador (app) ─────────────────────────────────────────────────────
@app.get("/app", include_in_schema=False)
async def studio(request: Request):
    """Interface de geração de vídeo (o produto em si). Requer login."""
    from app.auth.dependencies import get_optional_user
    user = await get_optional_user(request, None, None)
    if user is None:
        return RedirectResponse(url="/auth/login?next=/app", status_code=302)
    response = templates.TemplateResponse(request, "index.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


# ── Página de cadastro ───────────────────────────────────────────────────────
@app.get("/register", include_in_schema=False)
async def register_page(request: Request):
    """Página de criação de conta (CTA da landing)."""
    response = templates.TemplateResponse(request, "register.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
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
    """Página pública de visualização. Usa o R2 (DB) ou o arquivo local."""
    import json as _json

    # Proteção contra path traversal
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".mp4"):
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse("Arquivo inválido.", status_code=400)

    output_dir = OUTPUT_DIR
    local_exists = (output_dir / filename).exists()

    # Registro persistente (R2 + metadados)
    v = None
    try:
        from app.database import get_db_ctx
        from app.services.video_store import get_video
        async with get_db_ctx() as _db:
            v = await get_video(filename, _db)
    except Exception:
        v = None

    # URL do vídeo: R2 tem prioridade; senão arquivo local
    video_url = (v.r2_url if v and v.r2_url else
                 (f"/static/outputs/{filename}" if local_exists else None))

    if not video_url:
        from fastapi.responses import HTMLResponse
        return HTMLResponse(content=f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Vídeo não encontrado</title>
<style>
  body{{font-family:sans-serif;background:#0B0E1A;color:#E7E9F0;
    display:flex;flex-direction:column;align-items:center;
    justify-content:center;min-height:100vh;gap:16px;padding:20px;text-align:center;}}
  h2{{color:#6366F1;font-size:22px;}}
  p{{color:#8A90A6;font-size:14px;}}
  a{{display:inline-block;margin-top:12px;padding:12px 28px;
    background:linear-gradient(135deg,#6366F1,#8B5CF6);color:#fff;
    font-weight:700;border-radius:10px;text-decoration:none;}}
</style></head>
<body>
  <div style="font-size:48px">🎬</div>
  <h2>Vídeo não encontrado</h2>
  <p>O arquivo <code>{filename}</code> não foi encontrado.<br>
     Pode ter sido apagado ou a geração falhou.</p>
  <a href="/app">Gerar novo vídeo</a>
  &nbsp;
  <a href="/video/gallery" style="background:rgba(255,255,255,.1);color:#E7E9F0;">Ver galeria</a>
</body></html>""", status_code=404)

    # Metadados: DB tem prioridade; fallback meta JSON local
    stem  = filename[:-4]
    meta  = {}
    parts = stem.split("_")   # video_{id}_{ts}
    if len(parts) == 3:
        mp = output_dir / f"meta_{parts[1]}_{parts[2]}.json"
        if mp.exists():
            try:
                meta = _json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                pass

    thumb_url = (v.thumb_url if v and v.thumb_url else
                 (f"/static/outputs/thumb_{stem}.jpg"
                  if (output_dir / f"thumb_{stem}.jpg").exists() else None))

    response = templates.TemplateResponse(request, "watch.html", context={
        "filename":     filename,
        "video_url":    video_url,
        "download_url": f"/video/download/{filename}",
        "thumb_url":    thumb_url,
        "topic":        (v.topic if v and v.topic else meta.get("topic", filename)),
        "style":        (v.style if v and v.style else meta.get("style", "")),
        "duration":     (v.duration if v and v.duration else meta.get("duration", "")),
    })
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@app.get("/batch", include_in_schema=False)
async def batch_page(request: Request):
    from app.auth.dependencies import get_optional_user
    if await get_optional_user(request, None, None) is None:
        return RedirectResponse(url="/auth/login?next=/batch", status_code=302)
    response = templates.TemplateResponse(request, "batch.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@app.get("/admin", include_in_schema=False)
async def admin_page(request: Request):
    """Painel administrativo. Login exigido no servidor; verificação de role no JS do template."""
    from app.auth.dependencies import get_optional_user
    if await get_optional_user(request, None, None) is None:
        return RedirectResponse(url="/auth/login?next=/admin", status_code=302)
    response = templates.TemplateResponse(request, "admin.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@app.get("/dashboard", include_in_schema=False)
async def dashboard(request: Request):
    from app.auth.dependencies import get_optional_user
    if await get_optional_user(request, None, None) is None:
        return RedirectResponse(url="/auth/login?next=/dashboard", status_code=302)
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


@app.get("/factory", include_in_schema=False)
async def factory_page(request: Request):
    """Channel Factory — produção em série automatizada."""
    from app.auth.dependencies import get_optional_user
    user = await get_optional_user(request, None, None)
    if user is None:
        return RedirectResponse(url="/auth/login?next=/factory", status_code=302)
    response = templates.TemplateResponse(request, "factory.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@app.get("/developer", include_in_schema=False)
async def developer_page(request: Request):
    """Portal do desenvolvedor — API keys white-label."""
    from app.auth.dependencies import get_optional_user
    user = await get_optional_user(request, None, None)
    if user is None:
        return RedirectResponse(url="/auth/login?next=/developer", status_code=302)
    response = templates.TemplateResponse(request, "developer.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


# ── Páginas autenticadas adicionais (antes órfãs, agora roteadas) ──────────────
def _auth_page(template: str, route: str):
    """Fábrica de rota: serve um template, redirecionando anônimo para o login."""
    async def _page(request: Request):
        from app.auth.dependencies import get_optional_user
        user = await get_optional_user(request, None, None)
        if user is None:
            return RedirectResponse(url=f"/auth/login?next={route}", status_code=302)
        response = templates.TemplateResponse(request, template)
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response
    return _page

app.add_api_route("/billing", _auth_page("billing.html", "/billing"), include_in_schema=False)


@app.get("/billing/success", include_in_schema=False)
async def billing_success_page(request: Request):
    """Retorno do Stripe após pagamento — mostra o banner de confirmação."""
    from app.auth.dependencies import get_optional_user
    user = await get_optional_user(request, None, None)
    if user is None:
        return RedirectResponse(url="/auth/login?next=/billing", status_code=302)
    response = templates.TemplateResponse(request, "billing.html", {"success": True})
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


app.add_api_route("/onboarding", _auth_page("onboarding.html", "/onboarding"), include_in_schema=False)
app.add_api_route("/pipeline", _auth_page("pipeline.html", "/pipeline"), include_in_schema=False)
app.add_api_route("/documentario", _auth_page("documentary.html", "/documentario"), include_in_schema=False)
app.add_api_route("/reel", _auth_page("reel.html", "/reel"), include_in_schema=False)
app.add_api_route("/channel-intelligence", _auth_page("channel_intel.html", "/channel-intelligence"), include_in_schema=False)
app.add_api_route("/acquisition", _auth_page("acquisition.html", "/acquisition"), include_in_schema=False)
app.add_api_route("/hub", _auth_page("hub.html", "/hub"), include_in_schema=False)


@app.get("/ebook", include_in_schema=False)
async def ebook_sales(request: Request):
    """Página de vendas do ebook — pública, sem login."""
    from fastapi.responses import FileResponse
    p = Path(__file__).parent / "static" / "ebook" / "index.html"
    if p.exists():
        return FileResponse(str(p), media_type="text/html")
    # fallback: template na pasta templates
    tp = Path(__file__).parent / "templates" / "ebook_sales.html"
    if tp.exists():
        return templates.TemplateResponse(request, "ebook_sales.html")
    return Response("Página não encontrada", status_code=404)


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

    try:
        from app.services.cloud_storage import r2_enabled as _r2
        r2_active = _r2()
    except Exception:
        r2_active = False

    return {
        "status": "ok",
        "service": "Video AI Generator",
        "version": "1.0.0",
        "disk_free_mb": free_mb,
        "disk_ok": free_mb >= 400,
        "videos_stored": total_videos,
        "generation_slot_available": slot_available,
        "max_concurrent_videos": _MAX_CONCURRENT,
        "r2_storage": r2_active,
        "voice_mode_env": os.getenv("VOICE_MODE", "") or "(default-do-request)",
        "hf_voice_configured": bool(os.getenv("HF_SPACE_URL") and os.getenv("HF_TOKEN")),
        "hf_space_url_set": bool(os.getenv("HF_SPACE_URL")),
        "hf_token_set": bool(os.getenv("HF_TOKEN")),
        "youtube_oauth_configured": bool(os.getenv("YOUTUBE_CLIENT_ID") and os.getenv("YOUTUBE_CLIENT_SECRET")),
    }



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
