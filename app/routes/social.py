"""
Social Integration Engine — API endpoints.

OAuth login (browser redirects):
  GET  /social/tiktok/login                  → redirect to TikTok OAuth v2
  GET  /social/youtube/login                 → redirect to Google OAuth

OAuth callbacks (TikTok/Google redirect here):
  GET  /social/tiktok/callback               → exchange code, save channel
  GET  /social/youtube/callback              → exchange code, save channel

OAuth JSON API (programmatic, returns auth_url):
  GET  /social/connect/{platform}            → returns {auth_url, state, platform}

Channel management:
  GET  /social/channels                      → list connected channels
  GET  /social/channels/{id}                 → get channel
  DELETE /social/channels/{id}               → disconnect

Video sync:
  POST /social/channels/{id}/sync-videos     → trigger sync (background)
  GET  /social/channels/{id}/videos          → list synced videos
  GET  /social/videos/{id}                   → get video

Analytics:
  POST /social/channels/{id}/sync-analytics  → trigger collection (background)
  POST /social/videos/{id}/collect-metrics   → collect now (sync)
  GET  /social/videos/{id}/metrics           → analytics history
  GET  /social/videos/{id}/summary           → aggregated summary
"""
from __future__ import annotations
import logging
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, get_optional_user
from app.database import get_db
from app.schemas.social.channel import ChannelResponse, OAuthURLResponse
from app.schemas.social.video import VideoListResponse, VideoResponse
from app.schemas.social.analytics import AnalyticsResponse, AnalyticsSummary
from app.services.social import channel_service, video_service, analytics_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/social", tags=["Social Integration"])


# ── Helpers de isolamento por usuário ─────────────────────────────────────────

async def _owned_channel(channel_id: str, db: AsyncSession, current_user: dict | None):
    """Retorna o canal se pertencer ao usuário (ou for legado sem dono, ou admin); senão 404."""
    channel = await channel_service.get_channel(channel_id, db)
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    uid = (current_user or {}).get("id")
    if channel.user_id is not None and channel.user_id != uid and (current_user or {}).get("role") != "admin":
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


async def _owned_video(video_id: str, db: AsyncSession, current_user: dict | None):
    """Retorna o vídeo se o canal dele pertencer ao usuário; senão 404."""
    video = await video_service.get_video(video_id, db)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    await _owned_channel(video.channel_id, db, current_user)
    return video


# ── OAuth — login redirects (browser entry points) ───────────────────────────

@router.get(
    "/tiktok/login",
    include_in_schema=True,
    summary="Inicia o fluxo OAuth do TikTok — redireciona o browser para o TikTok",
    response_class=RedirectResponse,
    status_code=302,
)
async def tiktok_login(request: Request, current_user: dict | None = Depends(get_current_user)):
    """
    Browser entry point for TikTok OAuth v2.

    Flow:
      1. Validates TIKTOK_CLIENT_KEY and redirect_uri are configured.
      2. Generates a 256-bit random state token (CSRF protection).
      3. Stores state in the pending-states map (TTL = 10 min).
      4. Redirects the browser to https://www.tiktok.com/v2/auth/authorize/

    After TikTok authorization the browser lands at:
      GET /social/tiktok/callback?code=XXX&state=YYY&scopes=ZZZ
    """
    from app.integrations.tiktok.config import get_client_key, get_redirect_uri, TIKTOK_SCOPES

    # Validate config eagerly so errors surface as 500 before the redirect
    try:
        client_key   = get_client_key()
        redirect_uri = get_redirect_uri()
    except RuntimeError as exc:
        logger.error("[TikTok login] Configuration error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))

    result = channel_service.get_oauth_url("tiktok", user_id=(current_user or {}).get("id", ""))

    logger.info(
        "[TikTok login] Redirecting to TikTok OAuth | "
        "client_key=%s… redirect_uri=%s scopes=%s state=%s…",
        client_key[:8],
        redirect_uri,
        ",".join(TIKTOK_SCOPES),
        result["state"][:8],
    )

    return RedirectResponse(url=result["auth_url"], status_code=302)


@router.get(
    "/youtube/login",
    include_in_schema=True,
    summary="Inicia o fluxo OAuth do YouTube — redireciona o browser para o Google",
    response_class=RedirectResponse,
    status_code=302,
)
async def youtube_login(request: Request, current_user: dict | None = Depends(get_current_user)):
    """
    Browser entry point for YouTube OAuth 2.0.

    After Google authorization the browser lands at:
      GET /social/youtube/callback?code=XXX&state=YYY
    """
    from app.integrations.youtube.auth import _SCOPES as YT_SCOPES
    import os
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "")
    if not client_id:
        raise HTTPException(status_code=500, detail="YOUTUBE_CLIENT_ID is not configured")

    result = channel_service.get_oauth_url("youtube", user_id=(current_user or {}).get("id", ""))

    logger.info(
        "[YouTube login] Redirecting to Google OAuth | "
        "client_id=%s… state=%s…",
        client_id[:12],
        result["state"][:8],
    )

    return RedirectResponse(url=result["auth_url"], status_code=302)


# ── OAuth — JSON API (returns auth_url for programmatic use) ─────────────────

@router.get(
    "/connect/{platform}",
    response_model=OAuthURLResponse,
    summary="Retorna OAuth URL para uso programático (não redireciona)",
)
async def connect_channel(platform: str):
    try:
        return channel_service.get_oauth_url(platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{platform}/connect", include_in_schema=False)
async def connect_redirect(platform: str, request: Request):
    """Inicia o OAuth redirecionando o NAVEGADOR ao provedor (uso via link/botão).

    Vincula o canal ao usuário logado (user_id vai no state e é resgatado no callback).
    """
    user = await get_optional_user(request, None, None)
    if user is None:
        return RedirectResponse(url=f"/auth/login?next=/social/{platform}/connect", status_code=302)
    try:
        data = channel_service.get_oauth_url(platform, user_id=user.get("id", ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return RedirectResponse(url=data["auth_url"], status_code=302)


@router.get("/youtube/callback", include_in_schema=False)
async def youtube_callback(
    state: str,
    code: Optional[str] = None,
    error: Optional[str] = None,
    error_description: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """
    Google redirects the browser here after YouTube authorization.
    Returns an HTML page (not JSON) because this is a browser redirect, not an API call.
    """
    if error:
        logger.warning(
            "[OAuth] YouTube authorization denied | error=%s description=%s state=%s…",
            error, error_description, state[:8],
        )
        return _oauth_result_html(
            platform="YouTube",
            success=False,
            detail=error_description or error,
        )

    if not code:
        logger.warning("[OAuth] YouTube callback missing code | state=%s…", state[:8])
        return _oauth_result_html(platform="YouTube", success=False, detail="No authorization code received")

    logger.info("[OAuth] YouTube callback received | state=%s…", state[:8])
    try:
        channel = await channel_service.handle_oauth_callback("youtube", code, state, db)
        logger.info("[OAuth] YouTube connected | channel=%s name=%r", channel.id, channel.name)
        return _oauth_result_html(platform="YouTube", success=True, channel_name=channel.name)
    except Exception as exc:
        logger.exception("[OAuth] YouTube callback processing error | state=%s…", state[:8])
        return _oauth_result_html(platform="YouTube", success=False, detail=str(exc))


@router.get("/tiktok/callback", include_in_schema=False)
async def tiktok_callback(
    state: str,
    code: Optional[str] = None,
    scopes: Optional[str] = None,
    error: Optional[str] = None,
    error_description: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """
    TikTok redirects the browser here after authorization.

    TikTok OAuth v2 success:  ?code=XXX&state=YYY&scopes=ZZZ
    TikTok OAuth v2 denial:   ?error=access_denied&error_description=...&state=YYY

    Returns an HTML page (not JSON) because this is a browser redirect, not an API call.
    """
    if error:
        logger.warning(
            "[OAuth] TikTok authorization denied | error=%s description=%s state=%s…",
            error, error_description, state[:8],
        )
        return _oauth_result_html(
            platform="TikTok",
            success=False,
            detail=error_description or error,
        )

    if not code:
        logger.warning("[OAuth] TikTok callback missing code | state=%s…", state[:8])
        return _oauth_result_html(platform="TikTok", success=False, detail="No authorization code received")

    logger.info(
        "[OAuth] TikTok callback received | state=%s… scopes=%s",
        state[:8], scopes or "not_provided",
    )
    try:
        channel = await channel_service.handle_oauth_callback("tiktok", code, state, db)
        logger.info("[OAuth] TikTok connected | channel=%s name=%r", channel.id, channel.name)
        return _oauth_result_html(platform="TikTok", success=True, channel_name=channel.name)
    except Exception as exc:
        logger.exception("[OAuth] TikTok callback processing error | state=%s…", state[:8])
        return _oauth_result_html(platform="TikTok", success=False, detail=str(exc))


def _oauth_result_html(
    platform: str,
    success: bool,
    channel_name: str = "",
    detail: str = "",
) -> HTMLResponse:
    """
    Return a self-contained HTML page shown in the browser after the OAuth redirect.
    On success: shows channel name and auto-redirects to the app after 3 s.
    On failure: shows the error and a manual link back.
    """
    accent = "#FFD700" if success else "#FF5555"
    icon   = "✓" if success else "✕"
    title  = f"{platform} Conectado!" if success else f"Falha na Conexão {platform}"

    if success:
        body_html = f"""
        <div class="icon success">{icon}</div>
        <h1>{title}</h1>
        <p class="channel">@{channel_name}</p>
        <p class="sub">Canal conectado com sucesso. Redirecionando em <span id="t">3</span>s…</p>
        <a href="/" class="btn">Voltar ao App →</a>
        <script>
          let s=3;
          setInterval(()=>{{s--;document.getElementById('t').textContent=s;if(s<=0)location.href='/'}},1000);
        </script>"""
    else:
        safe_detail = detail.replace("<", "&lt;").replace(">", "&gt;")
        body_html = f"""
        <div class="icon error">{icon}</div>
        <h1>{title}</h1>
        <p class="sub">{safe_detail or "Ocorreu um erro durante a autorização."}</p>
        <a href="/" class="btn">Voltar ao App →</a>"""

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <title>{title} — Video AI Generator</title>
  <style>
    *{{box-sizing:border-box;margin:0;padding:0}}
    body{{font-family:-apple-system,BlinkMacSystemFont,'Inter',sans-serif;
         background:#08080f;color:#e8e8f0;display:flex;align-items:center;
         justify-content:center;min-height:100vh;padding:24px;text-align:center}}
    .card{{max-width:420px;width:100%;background:rgba(255,255,255,.05);
           border:1px solid rgba(255,255,255,.10);border-radius:20px;padding:48px 36px}}
    .icon{{font-size:56px;margin-bottom:20px;line-height:1}}
    .success{{color:#4ade80}}.error{{color:#ff5555}}
    h1{{font-size:22px;font-weight:800;margin-bottom:12px;
        background:linear-gradient(135deg,#fff 40%,{accent});
        -webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}}
    .channel{{font-size:16px;color:{accent};font-weight:700;margin-bottom:8px}}
    .sub{{color:#7070a0;font-size:14px;margin-bottom:28px;line-height:1.6}}
    .btn{{display:inline-block;padding:12px 28px;
          background:linear-gradient(135deg,#FFD700,#FF6B35);
          color:#000;font-weight:700;font-size:14px;
          border-radius:10px;text-decoration:none;transition:opacity .2s}}
    .btn:hover{{opacity:.85}}
  </style>
</head>
<body>
  <div class="card">{body_html}</div>
</body>
</html>"""
    status_code = 200 if success else 400
    return HTMLResponse(content=html, status_code=status_code)


# ── Channel CRUD ──────────────────────────────────────────────────────────────

@router.get(
    "/channels",
    response_model=List[ChannelResponse],
    summary="Lista todos os canais conectados",
)
async def list_channels(db: AsyncSession = Depends(get_db), current_user: dict | None = Depends(get_optional_user)):
    uid = (current_user or {}).get("id", "")
    return await channel_service.list_channels(db, user_id=uid)


@router.get(
    "/channels/{channel_id}",
    response_model=ChannelResponse,
    summary="Detalhes de um canal",
)
async def get_channel(channel_id: str, db: AsyncSession = Depends(get_db), current_user: dict = Depends(get_current_user)):
    return await _owned_channel(channel_id, db, current_user)


@router.delete(
    "/channels/{channel_id}",
    summary="Desconecta um canal",
)
async def disconnect_channel(channel_id: str, db: AsyncSession = Depends(get_db), current_user: dict = Depends(get_current_user)):
    await _owned_channel(channel_id, db, current_user)
    ok = await channel_service.disconnect_channel(channel_id, db)
    if not ok:
        raise HTTPException(status_code=404, detail="Channel not found")
    return {"status": "disconnected", "channel_id": channel_id}


# ── Video sync ────────────────────────────────────────────────────────────────

@router.post(
    "/channels/{channel_id}/sync-videos",
    summary="Sincroniza vídeos do canal em background",
)
async def sync_channel_videos(
    channel_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    await _owned_channel(channel_id, db, current_user)
    background_tasks.add_task(_bg_sync_videos, channel_id)
    return {"status": "sync_started", "channel_id": channel_id}


async def _bg_sync_videos(channel_id: str) -> None:
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        channel = await channel_service.get_channel(channel_id, db)
        if channel:
            await video_service.sync_videos(channel, db)


@router.get(
    "/channels/{channel_id}/videos",
    response_model=VideoListResponse,
    summary="Lista vídeos sincronizados do canal",
)
async def list_channel_videos(channel_id: str, db: AsyncSession = Depends(get_db), current_user: dict = Depends(get_current_user)):
    await _owned_channel(channel_id, db, current_user)
    videos = await video_service.list_videos(channel_id, db)
    return VideoListResponse(videos=videos, total=len(videos), channel_id=channel_id)


@router.get(
    "/videos/{video_id}",
    response_model=VideoResponse,
    summary="Detalhes de um vídeo",
)
async def get_video(video_id: str, db: AsyncSession = Depends(get_db), current_user: dict = Depends(get_current_user)):
    return await _owned_video(video_id, db, current_user)


# ── Analytics ─────────────────────────────────────────────────────────────────

@router.post(
    "/channels/{channel_id}/sync-analytics",
    summary="Coleta analytics de todos os vídeos do canal em background",
)
async def sync_channel_analytics(
    channel_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    await _owned_channel(channel_id, db, current_user)
    background_tasks.add_task(_bg_sync_analytics, channel_id)
    return {"status": "analytics_sync_started", "channel_id": channel_id}


async def _bg_sync_analytics(channel_id: str) -> None:
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        channel = await channel_service.get_channel(channel_id, db)
        if channel:
            await analytics_service.sync_channel_analytics(channel, db)


@router.post(
    "/videos/{video_id}/collect-metrics",
    response_model=AnalyticsResponse,
    summary="Coleta métricas atuais de um vídeo (síncrono)",
)
async def collect_video_metrics(video_id: str, db: AsyncSession = Depends(get_db), current_user: dict = Depends(get_current_user)):
    video = await _owned_video(video_id, db, current_user)

    channel = await channel_service.get_channel(video.channel_id, db)
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")

    try:
        return await analytics_service.collect_video_analytics(video, channel, db)
    except Exception as exc:
        logger.exception("Metrics collection error for video %s", video_id)
        raise HTTPException(status_code=502, detail=str(exc))


@router.get(
    "/videos/{video_id}/metrics",
    response_model=List[AnalyticsResponse],
    summary="Histórico de analytics de um vídeo",
)
async def get_video_metrics(
    video_id: str,
    limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    await _owned_video(video_id, db, current_user)
    return await analytics_service.get_video_analytics_history(video_id, db, limit)


@router.post(
    "/youtube/upload",
    summary="Faz upload de um vídeo gerado para o YouTube (canal conectado)",
)
async def youtube_upload_video(body: dict, db: AsyncSession = Depends(get_db), current_user: dict = Depends(get_current_user)):
    """
    Upload a generated video to a connected YouTube channel.

    Body fields:
      - channel_id (str): UUID of the YouTube SocialChannel
      - filename   (str): MP4 filename inside static/outputs/ (e.g. "video_abc_1234.mp4")
      - title      (str): YouTube video title
      - description (str, optional): Video description
      - privacy_status (str, optional): "unlisted" | "private" | "public" — default "unlisted"
    """
    from pathlib import Path as _Path
    from app.integrations.youtube.client import YouTubeClient

    channel_id     = str(body.get("channel_id", ""))
    filename       = str(body.get("filename", ""))
    title          = str(body.get("title", "Vídeo gerado por IA"))
    description    = str(body.get("description", ""))
    privacy_status = str(body.get("privacy_status", "unlisted"))

    if not channel_id:
        raise HTTPException(status_code=422, detail="channel_id is required")
    if not filename or not filename.endswith(".mp4"):
        raise HTTPException(status_code=422, detail="filename must be a .mp4 file")
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if privacy_status not in ("unlisted", "private", "public"):
        raise HTTPException(status_code=422, detail="privacy_status must be unlisted | private | public")

    channel = await _owned_channel(channel_id, db, current_user)
    if str(channel.platform.value) != "youtube":
        raise HTTPException(status_code=400, detail="Channel is not a YouTube channel")

    from pathlib import Path as _P
    outputs_dir = _P(__file__).parent.parent / "static" / "outputs"
    video_path  = outputs_dir / filename
    if not video_path.exists():
        raise HTTPException(status_code=404, detail=f"Video file not found: {filename}")

    try:
        access_token = await channel_service.ensure_valid_token(channel, db)
        yt = YouTubeClient(access_token)
        result = await yt.upload_video(
            file_path=str(video_path),
            title=title,
            description=description,
            privacy_status=privacy_status,
        )
    except Exception as exc:
        logger.exception("[YouTube] Upload failed | channel=%s file=%s", channel_id, filename)
        raise HTTPException(status_code=502, detail=f"YouTube upload failed: {exc}")

    logger.info("[YouTube] Upload complete | channel=%s video_id=%s", channel_id, result.get("video_id"))
    return result


@router.get(
    "/videos/{video_id}/summary",
    response_model=AnalyticsSummary,
    summary="Sumário agregado de analytics",
)
async def get_video_summary(video_id: str, db: AsyncSession = Depends(get_db), current_user: dict = Depends(get_current_user)):
    video = await _owned_video(video_id, db, current_user)

    summary = await analytics_service.get_analytics_summary(video_id, db)
    if not summary:
        raise HTTPException(status_code=404, detail="No analytics data found for this video")

    channel = await channel_service.get_channel(video.channel_id, db) if video else None
    platform = channel.platform.value if channel else "unknown"

    return AnalyticsSummary(
        platform=platform,
        **summary,
    )
