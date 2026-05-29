# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the Project

```bash
# Always use Python 3.12 stable — py -3.12 is the correct interpreter on this machine
# NOTE: 3.12.0b3 (beta) is broken (orjson DLL failure). Install Python 3.12.10+ stable.
py -3.12 -m uvicorn app.main:app --reload

# Production (Railway) uses Dockerfile; local dev uses the above
```

The app serves at `http://127.0.0.1:8000`. After code changes, uvicorn `--reload` picks them up automatically. Always do **Ctrl+Shift+R** in Chrome after template or JS changes.

## Environment

Copy `.env.example` to `.env`. Key variables:

| Variable | Purpose |
|---|---|
| `ENV` | `development` or `production` (enables HSTS, secure cookies) |
| `BASE_URL` | OAuth redirect base — `http://localhost:8000` locally |
| `ALLOWED_ORIGINS` | CORS — empty = localhost only; set to Railway URL in prod |
| `VOICE_MODE` | `LOCAL` forces XTTS for all requests, `API` forces edge-tts |
| `GROQ_API_KEY` | Script generation (required) |
| `HF_SPACE_URL` + `HF_TOKEN` | XTTS v2 voice cloning via HF Space |
| `R2_*` | Cloudflare R2 storage — if unset, falls back to local disk |
| `DATABASE_URL` | SQLite default; auto-converted to `postgresql+asyncpg://` |

## Architecture

### Request Flow for Video Generation

```
Browser (3-phase UI)
  → POST /video/scripts         # generates 3 script variants via Groq
  → GET  /video/progress/{jid}  # SSE stream (5 steps with % progress)
  → POST /video/generate        # main pipeline (sync, runs in threadpool)
       ├── AudioPipeline.generate_audio_for_video()
       │     ├── LOCAL: HF Space XTTS → WAV → FFmpeg → MP3
       │     └── API:   edge-tts → gTTS (ElevenLabs disabled)
       ├── create_video()        # PIL frames → FFmpeg → MP4
       ├── apply_logo_overlay()  # optional watermark
       ├── concat_with_intro_outro()
       └── cloud_storage.upload_video()  # R2 if configured, else local disk
```

`generate_video` is a synchronous `def` running in uvicorn's threadpool — it blocks for the full duration (30s–5min). The SSE progress stream is async and runs independently.

### Audio Pipeline (`app/services/audio_pipeline.py`)

Single entry point: `generate_audio_for_video()`. Priority:
1. `voice_mode=local` → `gerar_narracao_hf_space()` in `tts.py` (Gradio SSE API, 620s timeout, polls until complete) → WAV → `convert_wav_to_mp3()` with `-c:a libmp3lame` (fallback without explicit codec if libmp3lame unavailable)
2. `voice_mode=api` → `generate_audio()` in `tts.py` → edge-tts → gTTS

**Critical**: `ELEVENLABS_API_KEY` is intentionally popped from env before API calls — ElevenLabs is disabled. Do not re-enable without a valid key.

### Video Rendering (`app/services/video_editor.py`)

PIL generates 1080×1920 frames at 30fps. FFmpeg mixes audio + video. All FFmpeg labels use `[voc]`/`[mus]` (not `[v]`/`[m]`) to avoid conflicts with FFmpeg's implicit video stream label. After mix, output is probed for `Audio:` — if absent, falls back to direct `-map 1:a:0`.

### Storage (`app/services/cloud_storage.py`)

R2 integration is **optional and graceful** — if `R2_*` env vars are missing, all operations return `None`/`False` and the system uses local disk. After upload, `r2_url` is saved in `meta_{id}_{ts}.json` and the local MP4 is deleted. The download endpoint reads `r2_url` from meta and redirects (302) to R2.

### Authentication (`app/auth/`)

Supabase Google OAuth with PKCE. Tokens stored in httponly cookies (`sb_access_token`, `sb_refresh_token`). Cookie `secure` flag is `False` on HTTP (detected via `BASE_URL`), `True` on HTTPS. Auth dependencies: `get_current_user` (raises 401) and `get_optional_user` (returns None).

**Protected endpoints** (require `get_current_user`): `POST /video/generate`, `GET /video/list`, `GET /video/stats`, `DELETE /video/delete/{filename}`.

### Database (`app/database.py`)

SQLAlchemy async with auto-migration on startup (`init_db()`). The social integration DB (YouTube/TikTok OAuth tokens, analytics) runs separately from video metadata — videos use filesystem JSON files (`meta_{id}_{ts}.json`) in `app/static/outputs/`.

### HF Space (`hf_space/`)

Separate Gradio app deployed to `morais-01/voice-clone` on HuggingFace. Has its own `requirements.txt` (includes coqui-tts, torch, transformers). Push changes with `git push space master:main`. The space preprocesses `locutor_brasil.wav` to 22050Hz mono using `resample_poly` before XTTS inference, and splits text into ≤190 char chunks to stay under XTTS's 203-char language limit.

## Key Conventions

- **Video filename pattern**: `video_{10hex}_{unix_ts}.mp4` — same ID across audio, meta, thumbnail files.
- **Meta JSON** (`meta_{id}_{ts}.json`): stores `user_id`, `topic`, `r2_url`. Used for ownership checks on delete and list filtering.
- **SSE progress**: `_emit(jid, step, msg, pct, **kwargs)` pushes to a per-job `queue.Queue`. Frontend uses SSE as the source of truth; fetch body is fire-and-forget (avoids `BodyStreamBuffer was aborted` on long requests).
- **Rate limiting**: In-memory sliding window per IP — does not survive restarts and does not scale horizontally. 10 video generations/hour per IP.
- **Cleanup**: Runs every 6h, removes files older than `VIDEO_MAX_AGE_DAYS` (default 7). Patterns: `video_*.mp4`, `audio_*.mp3`, `meta_*.json`, `thumb_*.jpg`, etc.

## Deployment

- **Railway**: `railway.toml` uses `builder = "dockerfile"`. Set `ENV=production`, `BASE_URL`, `ALLOWED_ORIGINS`, `DATABASE_URL` (PostgreSQL plugin auto-provides this), `SENTRY_DSN`, and `R2_*` in Railway Variables.
- **Supabase**: Add `{BASE_URL}/auth/callback` to allowed Redirect URLs.
- **coqui-tts is NOT in the main `requirements.txt`** — it lives only in `hf_space/requirements.txt`. Adding it to the main app would break Railway builds (torch = 2GB+).
